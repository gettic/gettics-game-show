#include "gsb_buzzer.h"

#include <algorithm>
#include <cstring>

namespace gsb {

namespace {
constexpr uint64_t MS = 1000;
constexpr uint64_t SEC = 1000000;
constexpr uint64_t RESEND_BASE = 15 * MS;
constexpr uint32_t RESEND_JITTER_MS = 10;
constexpr uint64_t RESEND_SLOW_AFTER = 2 * SEC;
constexpr uint64_t RESEND_SLOW = 100 * MS;
constexpr uint64_t STATUS_EVERY = 2 * SEC;
constexpr uint64_t SCAN_AFTER = 3 * SEC;
constexpr uint64_t SCAN_STEP = 600 * MS;
constexpr uint64_t IDLE_PAIRED = 10ULL * 60 * SEC;
constexpr uint64_t IDLE_UNPAIRED = 5ULL * 60 * SEC;
constexpr uint64_t HOLD_REPAIR = 3 * SEC;
constexpr uint64_t PENDING_HUB_FOR = 60 * SEC;
constexpr uint64_t FLASH_FOR = 150 * MS;
constexpr uint64_t IDENTIFY_FOR = 3 * SEC;
constexpr uint64_t BATTERY_SHOW_FOR = 2 * SEC;
constexpr uint64_t LOW_BATTERY_SLEEP_AFTER = 3 * SEC;
constexpr uint64_t SLEEP_AFTER_CMD = 300 * MS;
constexpr uint64_t FW_START_AFTER = 2 * SEC;
constexpr uint8_t FW_MIN_BATTERY = 30;
const uint8_t WHITE[3] = {255, 255, 255};
const uint8_t BLACK[3] = {0, 0, 0};

void setc(uint8_t o[3], const uint8_t c[3]) { o[0] = c[0]; o[1] = c[1]; o[2] = c[2]; }
void scalec(uint8_t o[3], uint32_t num, uint32_t den) {
  for (int k = 0; k < 3; k++) o[k] = (uint8_t)((o[k] * num + den / 2) / den);
}
bool isBlack(const uint8_t c[3]) { return !c[0] && !c[1] && !c[2]; }

// color of an LED with an effect at time `now` (us)
void fxColor(uint8_t o[3], const uint8_t c[3], uint8_t fx, uint16_t ms, uint64_t now) {
  setc(o, c);
  if (fx == FX_OFF) { setc(o, BLACK); return; }
  if (fx == FX_BLINK) {
    uint32_t p = ms ? ms : 500;
    if ((now / MS) % p >= p / 2) setc(o, BLACK);
  } else if (fx == FX_PULSE) {
    uint32_t p = ms ? ms : 1500;
    uint32_t ph = (uint32_t)((now / MS) % p), half = p / 2 ? p / 2 : 1;
    uint32_t lvl = ph < half ? ph * 1000 / half : (p - ph) * 1000 / half;   // 0..1000
    scalec(o, 100 + lvl * 900 / 1000, 1000);                                  // 10 % .. 100 %
  }
}
}  // namespace

BuzzerCore::BuzzerCore(BuzzerIO& io, const uint8_t mac[6], const char* fw, const BuzzerStore& st, uint64_t now)
    : io_(io), fw_(fw), st_(st), ch_(st.ch >= 1 && st.ch <= 13 ? st.ch : 1), boot_time_(now) {
  memcpy(mac_, mac, 6);
  boot_ = (uint16_t)io_.random32();
  seq_ = (uint16_t)(io_.random32() | 1);
  lastActivity_ = now;
  lastHubBeacon_ = now;   // grace period before scanning
  lastAnyBeacon_ = now;
  nextStatus_ = now + 200 * MS;
  io_.setChannel(ch_);
}

// ---------------------------------------------------------------------------------------------- sending

void BuzzerCore::beginFrame(Writer& w, uint8_t type, uint16_t round, uint16_t seq) {
  Header h;
  h.type = type;
  h.seq = seq;
  h.bid = st_.bid;
  h.round = round;
  h.boot = boot_;
  w.header(h);
}

void BuzzerCore::queue(Writer& w, uint8_t type, uint16_t seq, uint16_t round, uint16_t pressNo, bool broadcast,
                       uint64_t now) {
  if (pend_.size() >= MAX_PENDING) {
    // Full (hub gone for a long time). Lobby presses (round 0) are the least important.
    auto it = std::find_if(pend_.begin(), pend_.end(), [](const Pend& p) { return p.type == FT_PRESS && p.round == 0; });
    if (it == pend_.end() && type == FT_PRESS && round == 0) return;
    if (it == pend_.end())
      it = std::find_if(pend_.begin(), pend_.end(), [](const Pend& p) { return p.type == FT_PRESS && p.pressNo > 1; });
    if (it != pend_.end()) pend_.erase(it);
  }
  Pend p;
  p.type = type;
  p.seq = seq;
  p.round = round;
  p.pressNo = pressNo;
  p.broadcast = broadcast;
  p.frame.assign(w.buf, w.buf + w.n);
  p.first = now;
  p.next = now;
  pend_.push_back(p);
  sendPend(pend_.back(), now);
}

void BuzzerCore::sendPend(Pend& p, uint64_t now) {
  const uint8_t* dest = nullptr;
  if (!p.broadcast && st_.paired) dest = st_.hub;
  io_.radioSend(dest, p.frame.data(), p.frame.size());
  if (now - p.first >= RESEND_SLOW_AFTER) p.next = now + RESEND_SLOW;
  else p.next = now + RESEND_BASE + (io_.random32() % (RESEND_JITTER_MS + 1)) * MS;
}

void BuzzerCore::sendAck(const uint8_t to[6], uint16_t ref) {
  Writer w;
  beginFrame(w, FT_ACK, 0, 0);
  w.bytes(to, 6);
  w.u16(ref);
  w.u8(0);
  io_.radioSend(to, w.buf, w.n);
}

void BuzzerCore::sendStatus(uint64_t now) {
  if (!st_.paired) return;
  Writer w;
  beginFrame(w, FT_STATUS, armed_, 0);
  w.u16(mvAvg_);
  w.u8((uint8_t)(int8_t)rssiB_);
  w.u32((uint32_t)((now - boot_time_) / SEC));
  w.str(fw_);
  io_.radioSend(st_.hub, w.buf, w.n);
}

void BuzzerCore::sendPairReq(uint64_t now) {
  pairReqAt_ = now;
  for (const auto& p : pend_)
    if (p.type == FT_PAIR_REQ) return;   // one at a time
  Writer w;
  uint16_t s = seq_++;
  beginFrame(w, FT_PAIR_REQ, 0, s);
  w.str(fw_);
  w.u8(0x1F);   // dome + A-D
  w.u8(LED_COUNT);
  queue(w, FT_PAIR_REQ, s, 0, 0, true, now);
}

void BuzzerCore::sendFwResult(uint8_t state, uint8_t err, uint64_t now) {
  Writer w;
  uint16_t s = seq_++;
  beginFrame(w, FT_FW_RESULT, 0, s);
  w.u8(state);
  w.u8(state == FWS_DONE ? 100 : 0);
  w.u8(err);
  w.str(fw_);
  if (state == FWS_ACCEPTED) {
    fwAcceptSeq_ = s;
    fwAcceptAcked_ = false;
  }
  queue(w, FT_FW_RESULT, s, 0, 0, false, now);
}

// ---------------------------------------------------------------------------------------------- buttons

void BuzzerCore::buttons(uint64_t now, uint8_t pressedMask, const uint64_t edges[BTN_COUNT]) {
  if (sleeping_) return;
  uint8_t pressed[BTN_COUNT];
  uint8_t np = 0;
  for (uint8_t i = 0; i < BTN_COUNT; i++) {
    Debouncer::Ev e = deb_[i].update(now, (pressedMask >> i) & 1, edges ? edges[i] : 0);
    if (e == Debouncer::PRESS) pressed[np++] = i;
    if (i == BTN_DOME && e == Debouncer::RELEASE) holdDone_ = false;
  }
  // two buttons at once: each counts, in order of first contact
  std::sort(pressed, pressed + np, [this](uint8_t a, uint8_t b) { return deb_[a].pressTime() < deb_[b].pressTime(); });
  for (uint8_t k = 0; k < np; k++) handlePress(pressed[k], deb_[pressed[k]].pressTime(), now);

  // dome held 3 s while a hub has pairing open: ask to (re)pair
  if (deb_[BTN_DOME].down() && !holdDone_ && now - deb_[BTN_DOME].pressTime() >= HOLD_REPAIR) {
    holdDone_ = true;
    if (lastPairBeacon_ && now - lastPairBeacon_ < 2 * SEC) sendPairReq(now);
  }
}

void BuzzerCore::handlePress(uint8_t btn, uint64_t t, uint64_t now) {
  lastActivity_ = now;
  if (!st_.paired) {
    if (btn == BTN_DOME) sendPairReq(now);
    return;
  }
  uint16_t round = 0, copy = 0, pno;
  uint32_t el = 0;
  if (armed_ && t >= armRx_) {
    round = armed_;
    copy = armCopy_;
    uint64_t d = t - armRx_;
    el = d > 0xFFFFFFFFULL ? 0xFFFFFFFFUL : (uint32_t)d;
    pno = ++pressCount_;
    bool fits = (mode_ == MODE_BUZZ && btn == BTN_DOME) || (mode_ == MODE_CHOICE && btn >= 1 && btn <= 4) ||
                (mode_ == MODE_TRUEFALSE && btn >= 1 && btn <= 2);
    if (fits && fb_ == FB_FLASH) {
      flashBtn_ = btn;
      flashUntil_ = now + FLASH_FOR;
    } else if (fits && fb_ == FB_HOLD && holdBtn_ == BTN_NONE) {
      holdBtn_ = btn;   // first press of the round (the default "locked" rule); the Pi can override with `led`
    }
  } else {
    pno = ++press0_;
  }
  Writer w;
  uint16_t s = seq_++;
  beginFrame(w, FT_PRESS, round, s);
  w.u8(btn);
  w.u16(copy);
  w.u32(el);
  w.u16(pno);
  queue(w, FT_PRESS, s, round, pno, false, now);
}

void BuzzerCore::battery(uint16_t mv, uint64_t now) {
  mvAvg_ = mvAvg_ ? (uint16_t)(((uint32_t)mvAvg_ * 3 + mv) / 4) : mv;
  if (!batShown_) {
    batShown_ = true;
    batShowUntil_ = now + BATTERY_SHOW_FOR;
  }
}

// ---------------------------------------------------------------------------------------------- receiving

bool BuzzerCore::seenHub(const Header& h) {
  if (h.seq == 0) return false;
  if (!hubBootKnown_ || hubBoot_ != h.boot) {
    hubBootKnown_ = true;
    hubBoot_ = h.boot;
    hubSeqs_.clear();
  }
  if (std::find(hubSeqs_.begin(), hubSeqs_.end(), h.seq) != hubSeqs_.end()) return true;
  hubSeqs_.push_back(h.seq);
  if (hubSeqs_.size() > 32) hubSeqs_.pop_front();
  return false;
}

void BuzzerCore::resetLeds() {
  for (auto& o : ov_) o = Ov();
  holdBtn_ = BTN_NONE;
  flashUntil_ = 0;
}

void BuzzerCore::applyLeds(const LedSet* l, uint8_t n) {
  holdBtn_ = BTN_NONE;   // an explicit light command from the Pi wins over local feedback
  for (uint8_t k = 0; k < n; k++) {
    if (l[k].i >= LED_COUNT) continue;   // later variants may have more lights
    Ov& o = ov_[l[k].i];
    if (l[k].fx == FX_AUTO) { o = Ov(); continue; }
    o.on = true;
    setc(o.rgb, l[k].rgb);
    o.fx = l[k].fx;
    o.ms = l[k].ms;
  }
}

void BuzzerCore::saveIfChanged(const BuzzerStore& b) {
  bool same = b.paired == st_.paired && macEq(b.hub, st_.hub) && b.bid == st_.bid &&
              memcmp(b.color, st_.color, 3) == 0 && b.ch == st_.ch && b.bright == st_.bright;
  if (!same) io_.save(st_);   // flash is only written when something really changed
}

void BuzzerCore::onRadio(const uint8_t src[6], const uint8_t* d, size_t n, int rssi, uint64_t rx) {
  if (sleeping_) return;
  Reader r(d, n);
  Header h;
  if (!r.header(h)) return;
  const bool fromHub = st_.paired && macEq(src, st_.hub);
  // a hub we asked to pair with: it had pairing open in the last 5 s, and we asked in the last 60 s
  bool fromPairing = false;
  if (pairReqAt_ && rx - pairReqAt_ < PENDING_HUB_FOR)
    for (const auto& p : pairHubs_)
      if (macEq(p.mac, src) && rx - p.at < 5 * SEC) fromPairing = true;

  if (h.type == FT_BEACON) {
    uint8_t ch = r.u8(), flags = r.u8();
    r.u32();
    if (r.bad()) return;
    (void)ch;
    lastAnyBeacon_ = rx;
    if (flags & 1) {
      lastPairBeacon_ = rx;
      bool known = false;
      for (auto& p : pairHubs_)
        if (macEq(p.mac, src)) { p.at = rx; known = true; }
      if (!known) {
        if (pairHubs_.size() >= 4) pairHubs_.erase(pairHubs_.begin());
        PairHub p;
        memcpy(p.mac, src, 6);
        p.at = rx;
        pairHubs_.push_back(p);
      }
    }
    if (fromHub) {
      lastHubBeacon_ = rx;
      rssiB_ = rssi;
      heardHub_ = true;
    }
    if (scan_ && (fromHub || !st_.paired)) {
      scan_ = false;
      if (st_.paired && st_.ch != ch_) {
        BuzzerStore b = st_;
        st_.ch = ch_;
        saveIfChanged(b);
      }
    }
    return;
  }
  if (h.type == FT_ACK) {
    uint8_t target[6];
    r.bytes(target, 6);
    uint16_t ref = r.u16();
    r.u8();
    if (r.bad() || !macEq(target, mac_)) return;
    for (size_t i = 0; i < pend_.size(); i++) {
      if (pend_[i].seq != ref) continue;
      bool pair = pend_[i].type == FT_PAIR_REQ;
      if (!fromHub && !pair) return;   // only our own hub confirms presses (any hub may confirm a pair request)
      if (pend_[i].type == FT_FW_RESULT && ref == fwAcceptSeq_) fwAcceptAcked_ = true;
      pend_.erase(pend_.begin() + (long)i);
      return;
    }
    return;
  }
  if (h.type == FT_ASSIGN) {
    uint8_t target[6], rgb[3];
    r.bytes(target, 6);
    uint16_t bid = r.u16();
    r.bytes(rgb, 3);
    r.u8();   // channel (we are already on it)
    if (r.bad() || !macEq(target, mac_) || bid == 0 || bid == BID_ALL) return;
    if (!fromHub && st_.paired && !fromPairing) return;
    BuzzerStore b = st_;
    bool reassign = !st_.paired || !macEq(st_.hub, src) || st_.bid != bid;
    st_.paired = 1;
    memcpy(st_.hub, src, 6);
    st_.bid = bid;
    setc(st_.color, rgb);
    st_.ch = ch_;
    saveIfChanged(b);   // the same id again only changes the color
    if (reassign) {
      armed_ = 0;
      hubBootKnown_ = false;
      // presses still waiting were made under the old id: they would be wrong now
      pend_.erase(std::remove_if(pend_.begin(), pend_.end(), [](const Pend& p) { return p.type == FT_PRESS; }),
                  pend_.end());
    }
    pairReqAt_ = 0;
    lastHubBeacon_ = rx;
    scan_ = false;
    seenHub(h);
    sendAck(src, h.seq);
    return;
  }
  if (!fromHub) return;   // everything else only from our own hub radio
  lastHubBeacon_ = std::max(lastHubBeacon_, rx);
  const bool dup = seenHub(h);
  Targets t;
  switch (h.type) {
    case FT_ARM: {
      r.targets(t);
      uint16_t copy = r.u16();
      uint8_t mode = r.u8(), fb = r.u8();
      LedSet l[MAX_LEDSET];
      uint8_t nl = r.ledsets(l, MAX_LEDSET);
      if (r.bad()) return;
      bool mine = t.has(st_.bid);
      if (!dup) {
        resetLeds();
        if (mine) {
          if (armed_ != h.round) {
            armed_ = h.round;
            armRx_ = rx;
            armCopy_ = copy;
            pressCount_ = 0;
          }
          mode_ = mode;
          fb_ = fb;
          applyLeds(l, nl);
        } else {
          armed_ = 0;   // not in this round: presses report round 0
        }
      }
      if (mine) sendAck(src, h.seq);
      return;
    }
    case FT_LOCK: {
      r.targets(t);
      if (r.bad() || !t.has(st_.bid)) return;
      if (!dup && armed_ == h.round) armed_ = 0;
      sendAck(src, h.seq);
      return;
    }
    case FT_LED: {
      r.targets(t);
      LedSet l[MAX_LEDSET];
      uint8_t nl = r.ledsets(l, MAX_LEDSET);
      if (r.bad() || !t.has(st_.bid)) return;
      if (!dup) applyLeds(l, nl);
      sendAck(src, h.seq);
      return;
    }
    case FT_REVEAL: {
      uint8_t correct = r.u8(), right[3], wrong[3];
      r.bytes(right, 3);
      r.bytes(wrong, 3);
      uint8_t cnt = r.u8();
      uint8_t pick = BTN_NONE;
      for (uint8_t i = 0; i < cnt; i++) {
        uint16_t b = r.u16();
        uint8_t btn = r.u8();
        if (b == st_.bid) pick = btn;
      }
      if (r.bad()) return;
      if (!dup) {
        if (revealRound_ != h.round) {
          revealRound_ = h.round;
          revealPick_ = BTN_NONE;
        }
        if (pick != BTN_NONE) revealPick_ = pick;
        for (auto& o : ov_) o = Ov();
        holdBtn_ = BTN_NONE;
        flashUntil_ = 0;
        for (uint8_t i = LED_A; i <= LED_D; i++) {   // answer buttons off; the band stays on auto (= dome)
          ov_[i].on = true;
          ov_[i].fx = FX_OFF;
        }
        uint8_t lc = ledOfButton(correct), lp = ledOfButton(revealPick_);
        if (lc != LED_NONE) {
          ov_[lc].on = true;
          ov_[lc].fx = FX_SOLID;
          setc(ov_[lc].rgb, right);
        }
        if (lp != LED_NONE) {
          if (lp != lc) {
            ov_[lp].on = true;
            ov_[lp].fx = FX_SOLID;
            setc(ov_[lp].rgb, wrong);
          }
          ov_[LED_DOME].on = true;
          ov_[LED_DOME].fx = FX_SOLID;
          setc(ov_[LED_DOME].rgb, revealPick_ == correct ? right : wrong);
        }
      }
      sendAck(src, h.seq);
      return;
    }
    case FT_SLEEP:
    case FT_IDENTIFY: {
      r.targets(t);
      if (r.bad() || !t.has(st_.bid)) return;
      if (!dup) {
        if (h.type == FT_SLEEP) sleepAt_ = rx + SLEEP_AFTER_CMD;
        else identUntil_ = rx + IDENTIFY_FOR;
      }
      sendAck(src, h.seq);
      return;
    }
    case FT_CONFIG: {
      uint8_t bright = r.u8();
      if (r.bad()) return;
      if (!dup) {
        BuzzerStore b = st_;
        st_.bright = bright;
        saveIfChanged(b);
      }
      sendAck(src, h.seq);
      return;
    }
    case FT_UNASSIGN: {
      uint8_t target[6];
      r.bytes(target, 6);
      if (r.bad() || !macEq(target, mac_)) return;
      sendAck(src, h.seq);
      if (!dup) {
        BuzzerStore b = st_;
        st_.paired = 0;
        st_.bid = 0;
        memset(st_.hub, 0, 6);
        armed_ = 0;
        saveIfChanged(b);
      }
      return;
    }
    case FT_SET_CHANNEL: {
      uint8_t ch = r.u8();
      uint16_t after = r.u16();
      if (r.bad() || ch < 1 || ch > 13) return;
      if (!dup) {
        chNew_ = ch;
        chSwitchAt_ = rx + (uint64_t)after * MS;
        if (chSwitchAt_ == 0) chSwitchAt_ = 1;
      }
      sendAck(src, h.seq);
      return;
    }
    case FT_PING: {
      r.targets(t);
      uint16_t counter = r.u16();
      if (r.bad() || !t.has(st_.bid)) return;
      Writer w;
      beginFrame(w, FT_PONG, 0, 0);
      w.u16(counter);
      w.u8((uint8_t)(int8_t)rssi);
      io_.radioSend(st_.hub, w.buf, w.n);
      return;
    }
    case FT_FW_UPDATE: {
      r.targets(t);
      uint16_t upd = r.u16();
      uint8_t part = r.u8(), total = r.u8(), len = r.u8();
      uint8_t buf[FRAME_MAX];
      r.bytes(buf, len);
      if (r.bad() || !t.has(st_.bid)) return;
      sendAck(src, h.seq);
      if (!dup) fwPart(upd, part, total, buf, len, rx);
      return;
    }
    default:
      return;
  }
}

void BuzzerCore::fwPart(uint16_t upd, uint8_t part, uint8_t total, const uint8_t* d, uint8_t len, uint64_t now) {
  if (total == 0 || part >= total || fwStarted_) return;
  if (upd != fwUpd_ || total != fwTotal_) {
    fwUpd_ = upd;
    fwTotal_ = total;
    fwParts_.assign(total, std::vector<uint8_t>());
    fwGot_.assign(total, false);
  }
  fwParts_[part].assign(d, d + len);
  fwGot_[part] = true;
  for (bool g : fwGot_)
    if (!g) return;
  std::vector<uint8_t> blob;
  for (auto& p : fwParts_) blob.insert(blob.end(), p.begin(), p.end());
  fwTotal_ = 0;   // done with this update's parts
  FwRequest q;
  bool haveSha = false, haveSig = false;
  for (size_t i = 0; i + 2 <= blob.size();) {
    uint8_t tag = blob[i], l = blob[i + 1];
    if (i + 2 + l > blob.size()) break;
    const uint8_t* v = blob.data() + i + 2;
    std::string s((const char*)v, l);
    switch (tag) {
      case 1: q.fw = s; break;
      case 2: q.url = s; break;
      case 3: if (l == 4) q.size = v[0] | (v[1] << 8) | (v[2] << 16) | ((uint32_t)v[3] << 24); break;
      case 4: if (l == 32) { memcpy(q.sha256, v, 32); haveSha = true; } break;
      case 5: if (l == 64) { memcpy(q.sig, v, 64); haveSig = true; } break;
      case 6: q.ssid = s; break;
      case 7: q.pass = s; break;
      default: break;   // unknown tags are skipped (newer hubs)
    }
    i += 2 + l;
  }
  if (q.fw.empty() || q.url.empty() || q.ssid.empty() || !q.size || !haveSha || !haveSig) {
    sendFwResult(FWS_FAILED, FWE_BAD_REQUEST, now);
    return;
  }
  if (batteryPct() < FW_MIN_BATTERY) {
    sendFwResult(FWS_FAILED, FWE_LOW_BATTERY, now);
    return;
  }
  fwReq_ = q;
  fwReady_ = true;
  fwStartAt_ = now + FW_START_AFTER;
  sendFwResult(FWS_ACCEPTED, FWE_NONE, now);
}

void BuzzerCore::fwFailed(uint8_t err, uint64_t now) {
  fwStarted_ = false;
  fwReady_ = false;
  ch_ = st_.ch;
  io_.setChannel(ch_);
  lastHubBeacon_ = now;
  sendFwResult(FWS_FAILED, err, now);
}

void BuzzerCore::fwUpdatedTo(const std::string& version) { fwDone_ = version; }

// ---------------------------------------------------------------------------------------------- time

void BuzzerCore::tick(uint64_t now) {
  if (sleeping_) return;
  for (auto& p : pend_)
    if (now >= p.next) sendPend(p, now);

  if (chSwitchAt_ && now >= chSwitchAt_) {
    chSwitchAt_ = 0;
    ch_ = chNew_;
    io_.setChannel(ch_);
    BuzzerStore b = st_;
    st_.ch = ch_;
    saveIfChanged(b);
    lastHubBeacon_ = now;   // give the hub time to follow before scanning
  }

  uint64_t contact = st_.paired ? lastHubBeacon_ : lastAnyBeacon_;
  if (!scan_ && now - contact > SCAN_AFTER) {
    scan_ = true;
    nextScan_ = now;
  }
  if (scan_ && now >= nextScan_) {
    ch_ = (uint8_t)(ch_ % 13 + 1);
    io_.setChannel(ch_);
    nextScan_ = now + SCAN_STEP;
  }

  if (st_.paired && now >= nextStatus_) {
    sendStatus(now);
    nextStatus_ = now + STATUS_EVERY;
  }

  if (!fwDone_.empty() && st_.paired && !scan_ && now - lastHubBeacon_ < SCAN_AFTER) {
    sendFwResult(FWS_DONE, FWE_NONE, now);
    fwDone_.clear();
  }
  if (fwReady_ && !fwStarted_ && (fwAcceptAcked_ || now >= fwStartAt_)) {
    fwStarted_ = true;
    io_.startFirmwareUpdate(fwReq_);
  }

  if (!lowBat_ && mvAvg_ && mvAvg_ < BATTERY_EMPTY_MV) {
    lowBat_ = true;
    sendStatus(now);
    sleepAt_ = now + LOW_BATTERY_SLEEP_AFTER;
  }
  uint64_t idleFrom = std::max(lastActivity_, st_.paired ? lastHubBeacon_ : boot_time_);
  if (!sleepAt_ && !fwStarted_ && now - idleFrom > (st_.paired ? IDLE_PAIRED : IDLE_UNPAIRED)) sleepAt_ = now;
  if (sleepAt_ && now >= sleepAt_) {
    sleeping_ = true;
    io_.requestSleep();
  }
}

void BuzzerCore::render(uint64_t now, uint8_t out[LED_COUNT][3]) const {
  const uint8_t holdLed = ledOfButton(holdBtn_), flashLed = ledOfButton(flashBtn_);
  for (uint8_t i = 0; i < LED_COUNT; i++) {
    uint8_t* c = out[i];
    if (i == LED_BAND && !ov_[i].on) {   // band on auto = a copy of the dome, whatever the dome shows
      setc(c, out[LED_DOME]);
      continue;
    }
    if (ov_[i].on) {
      fxColor(c, ov_[i].rgb, ov_[i].fx, ov_[i].ms, now);
    } else if (i == LED_DOME) {
      if (!st_.paired) fxColor(c, WHITE, FX_PULSE, 2000, now);             // not paired yet
      else if (scan_) fxColor(c, st_.color, FX_BLINK, 1000, now);          // looking for the hub
      else setc(c, st_.color);                                             // player color
    } else {
      setc(c, BLACK);
    }
    if (holdLed != LED_NONE) {
      if (i == holdLed) { if (isBlack(c)) setc(c, WHITE); }
      else if (i >= LED_A) scalec(c, 1, 4);   // other answer buttons dim
    }
    if (now < flashUntil_ && i == flashLed) setc(c, WHITE);
    if (now < identUntil_) fxColor(c, WHITE, FX_BLINK, 250, now);
    if (now < batShowUntil_ && i == LED_DOME) {
      static const uint8_t G[3] = {0, 255, 0}, Y[3] = {255, 160, 0}, R[3] = {255, 0, 0};
      uint8_t p = batteryPct();
      setc(c, p >= 50 ? G : p >= 20 ? Y : R);
    }
    if (lowBat_) {
      static const uint8_t R[3] = {255, 0, 0};
      if (i == LED_DOME) fxColor(c, R, FX_BLINK, 300, now);
      else setc(c, BLACK);
    }
    if (fwStarted_) {
      static const uint8_t B[3] = {0, 80, 255};
      if (i == LED_DOME) fxColor(c, B, FX_PULSE, 2000, now);
      else setc(c, BLACK);
    }
  }
  for (uint8_t i = 0; i < LED_COUNT; i++) scalec(out[i], st_.bright, 255);
}

}  // namespace gsb
