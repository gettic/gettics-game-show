#include "gsb_hub.h"

#include <algorithm>
#include <cstring>

#include "gsb_util.h"

namespace gsb {

namespace {

constexpr uint64_t MS = 1000;
constexpr uint64_t SEC = 1000000;
constexpr uint64_t RESEND_FAST = 20 * MS;     // until delivered or 1 s
constexpr uint64_t RESEND_SLOW = 200 * MS;    // background resends to buzzers that are missing
constexpr uint64_t DELIVERY_AFTER = 1 * SEC;
constexpr uint64_t GIVE_UP = 30 * SEC;
constexpr uint64_t BEACON_EVERY = 500 * MS;
constexpr uint64_t CHANNEL_SWITCH_AFTER = 300 * MS;
constexpr uint64_t ARM_DONE_MAX = 50 * MS;    // an ARM copy's send-done later than this is not trusted
constexpr size_t REVEAL_PER_FRAME = 60;
constexpr size_t FW_CHUNK = 180;
constexpr size_t LIST_BUDGET = 180;   // characters per bid list in one event line (512-byte line limit)

bool getInt(const JVal& c, const char* k, long long& v, long long lo, long long hi, bool required, long long def) {
  const JVal* x = c.get(k);
  if (!x || x->k == JVal::NUL) {
    v = def;
    return !required;
  }
  if (!x->isNum() || !x->isInt || x->i < lo || x->i > hi) return false;
  v = x->i;
  return true;
}

bool getStr(const JVal& c, const char* k, std::string& v, bool required, const char* def) {
  const JVal* x = c.get(k);
  if (!x || x->k == JVal::NUL) {
    v = def;
    return !required;
  }
  if (!x->isStr()) return false;
  v = x->s;
  return true;
}

bool parseTargets(const JVal* to, Targets& t) {
  t.all = true;
  t.n = 0;
  if (!to || to->k == JVal::NUL) return true;
  if (to->isStr()) return to->s == "all";
  if (to->k != JVal::ARR || to->a.size() > MAX_TARGETS) return false;
  t.all = false;
  for (const auto& v : to->a) {
    if (!v.isNum() || !v.isInt || v.i < 1 || v.i > 65534) return false;
    t.bids[t.n++] = (uint16_t)v.i;
  }
  return true;
}

bool parseLeds(const JVal* l, LedSet* out, uint8_t& n) {
  n = 0;
  if (!l || l->k == JVal::NUL) return true;
  if (l->k != JVal::ARR || l->a.size() > MAX_LEDSET) return false;
  for (const auto& e : l->a) {
    if (e.k != JVal::OBJ) return false;
    LedSet s;
    long long i, ms;
    const JVal* iv = e.get("i");
    if (iv && iv->isStr()) {   // named light: "dome", "band", "A".."D" (PROTOCOL.md A4.2)
      int x = ledFromName(iv->s);
      if (x < 0) return false;
      i = x;
    } else if (!getInt(e, "i", i, 0, 15, true, 0)) {
      return false;
    }
    const JVal* f = e.get("fx");
    if (f && f->k != JVal::NUL) {
      if (!f->isStr()) return false;
      int x = fxFromName(f->s);
      if (x < 0) return false;
      s.fx = (uint8_t)x;
    }
    const JVal* cv = e.get("c");
    if (cv && cv->k != JVal::NUL) {
      if (!cv->isStr() || !parseColor(cv->s, s.rgb)) return false;
    } else if (s.fx != FX_OFF && s.fx != FX_AUTO) {
      return false;
    }
    if (!getInt(e, "ms", ms, 0, 65535, false, 0)) return false;
    s.i = (uint8_t)i;
    s.ms = (uint16_t)ms;
    out[n++] = s;
  }
  return true;
}

// "[1,2,3]" cut to a budget; returns how many were left out.
std::string listCut(const std::vector<uint16_t>& v, size_t& omitted) {
  std::string s = "[";
  omitted = 0;
  for (size_t i = 0; i < v.size(); i++) {
    std::string item = std::to_string(v[i]);
    if (s.size() + item.size() + 2 > LIST_BUDGET) {
      omitted = v.size() - i;
      break;
    }
    if (i) s += ',';
    s += item;
  }
  return s + "]";
}

bool contains(const std::vector<uint16_t>& v, uint16_t x) { return std::find(v.begin(), v.end(), x) != v.end(); }

void tlvStr(std::vector<uint8_t>& b, uint8_t tag, const std::string& s) {
  b.push_back(tag);
  b.push_back((uint8_t)s.size());
  b.insert(b.end(), s.begin(), s.end());
}
void tlvBytes(std::vector<uint8_t>& b, uint8_t tag, const uint8_t* p, size_t n) {
  b.push_back(tag);
  b.push_back((uint8_t)n);
  b.insert(b.end(), p, p + n);
}

}  // namespace

HubCore::HubCore(HubIO& io, const uint8_t mac[6], const char* fw, uint8_t channel)
    : io_(io), fw_(fw), ch_(channel) {
  memcpy(mac_, mac, 6);
  boot_ = io_.random32();
  seq_ = (uint16_t)(io_.random32() | 1);
}

void HubCore::begin(uint64_t now) {
  start_ = now;
  io_.setChannel(ch_);
  nextBeacon_ = now;
  nextHb_ = now + SEC;
  nextLostCheck_ = now;
  sendHello();
}

// ---------------------------------------------------------------------------------------------- serial out

JObj HubCore::ev(const char* name, bool numbered) {
  JObj o;
  o.str("ev", name);
  if (numbered) o.num("n", ++n_);
  return o;
}

void HubCore::emit(const JObj& o, bool numbered) {
  std::string line = o.done();
  io_.serialWrite(line + "\n");
  if (numbered) {
    ring_.emplace_back(n_, line);
    if (ring_.size() > RING) ring_.pop_front();
  }
}

void HubCore::ok(long long id) { emit(ev("ok", false).num("id", id), false); }

void HubCore::err(long long id, const char* code, const std::string& msg) {
  emit(ev("err", false).num("id", id).str("code", code).str("msg", msg), false);
}

void HubCore::sendHello() {
  emit(ev("hello", false)
           .str("role", "hub_radio")
           .num("proto", PROTO)
           .str("fw", fw_)
           .str("mac", macToStr(mac_))
           .num("ch", ch_)
           .str("boot", hex32(boot_))
           .num("n", n_)
           .num("max_line", MAX_LINE),
       false);
}

void HubCore::emitBuzzer(const Buz& b, uint64_t now) {
  JObj o = ev("buzzer", true);
  o.num("bid", b.bid).str("mac", macToStr(b.mac)).str("fw", b.fw);
  if (b.batMv) o.num("bat_pct", batteryPercent(b.batMv));
  else o.null("bat_pct");
  o.num("rssi", b.rssi).num("last_seen_ms", (long long)((now - b.lastSeen) / MS));
  emit(o, true);
}

// ---------------------------------------------------------------------------------------------- serial in

void HubCore::onSerialBytes(const char* d, size_t n, uint64_t now) {
  for (size_t i = 0; i < n; i++) {
    char c = d[i];
    if (c == '\n') {
      if (discarding_) {
        err(0, "line_too_long", "line longer than 512 bytes");
      } else {
        if (!line_.empty() && line_.back() == '\r') line_.pop_back();
        if (!line_.empty()) onSerialLine(line_, now);
      }
      line_.clear();
      discarding_ = false;
      continue;
    }
    if (discarding_) continue;
    line_ += c;
    if (line_.size() + 1 > MAX_LINE) {
      discarding_ = true;
      line_.clear();
    }
  }
}

void HubCore::onSerialLine(const std::string& line, uint64_t now) {
  JVal c;
  if (!jsonParse(line, c) || c.k != JVal::OBJ) {
    err(0, "bad_json", "not a JSON object");
    return;
  }
  long long id = 0;
  const JVal* idv = c.get("id");
  if (idv && idv->isNum() && idv->isInt) id = idv->i;
  const JVal* name = c.get("cmd");
  if (!name || !name->isStr()) {
    err(id, "bad_args", "no cmd");
    return;
  }
  handleCommand(c, id, now);
}

void HubCore::handleCommand(const JVal& c, long long id, uint64_t now) {
  const std::string& cmd = c.get("cmd")->s;
  Targets t;

  auto bad = [&](const char* what) { err(id, "bad_args", what); };
  // make room for `count` new radio entries (returns false = busy)
  auto room = [&](size_t count) {
    out_.erase(std::remove_if(out_.begin(), out_.end(),
                              [](const Out& o) { return o.done && (o.reported || o.cmdId < 0); }),
               out_.end());
    while (out_.size() + count > MAX_OUT) {
      auto it = std::find_if(out_.begin(), out_.end(), [](const Out& o) { return o.ready && o.reported; });
      if (it == out_.end()) return false;
      out_.erase(it);
    }
    return true;
  };
  auto emptyDelivery = [&]() {
    emit(ev("delivery", true).num("id", id).raw("acked", "[]").raw("missing", "[]"), true);
  };

  if (cmd == "info") {
    sendHello();
    ok(id);
    return;
  }
  if (cmd == "sync") {
    long long after;
    std::string boot;
    if (!getInt(c, "after", after, 0, 0xFFFFFFFFLL, false, 0) || !getStr(c, "boot", boot, false, "")) {
      bad("after/boot");
      return;
    }
    if (boot != hex32(boot_)) after = 0;
    ok(id);
    for (const auto& e : ring_)
      if (e.first > (uint32_t)after) io_.serialWrite(e.second + "\n");
    return;
  }
  if (cmd == "list") {
    for (const auto& b : buz_)
      if (b.bid) emitBuzzer(b, now);
    ok(id);
    return;
  }
  if (cmd == "config") {
    long long bright, st, lo;
    if (!getInt(c, "bright_max", bright, 0, 255, false, -1) || !getInt(c, "status_s", st, 1, 3600, false, statusS_) ||
        !getInt(c, "lost_s", lo, 2, 600, false, lostS_)) {
      bad("bright_max 0-255, status_s 1-3600, lost_s 2-600");
      return;
    }
    statusS_ = (uint32_t)st;
    lostS_ = (uint32_t)lo;
    if (bright >= 0) {
      if (!room(1)) { err(id, "busy", "radio queue full"); return; }
      ok(id);
      Writer w;
      uint16_t s = seq_++;
      startHeader(w, FT_CONFIG, 0, s);
      w.u8((uint8_t)bright);
      addOut(FT_CONFIG, w, s, id, Targets(), now);
    } else {
      ok(id);
    }
    return;
  }
  if (cmd == "arm") {
    long long round;
    std::string mode, fb;
    LedSet leds[MAX_LEDSET];
    uint8_t nl = 0;
    if (!getInt(c, "round", round, 1, 65535, true, 0)) { bad("round 1-65535"); return; }
    if (!getStr(c, "mode", mode, false, "buzz") || modeFromName(mode) < 0) { bad("mode"); return; }
    if (!getStr(c, "feedback", fb, false, "none") || feedbackFromName(fb) < 0) { bad("feedback"); return; }
    if (!parseLeds(c.get("leds"), leds, nl)) { bad("leds"); return; }
    if (!parseTargets(c.get("to"), t)) { bad("to"); return; }
    if (!room(1)) { err(id, "busy", "radio queue full"); return; }
    ok(id);
    // time zero bookkeeping for this round (a new arm always starts a new time base)
    rt_[1] = rt_[0];
    rt_[0] = RoundTimes();
    rt_[0].round = (uint16_t)round;
    Writer w;
    uint16_t s = seq_++;
    startHeader(w, FT_ARM, (uint16_t)round, s);
    w.targets(t);   // also sent when the list is empty: buzzers not listed disarm (round 0)
    size_t copyOff = w.n;
    w.u16(0);
    w.u8((uint8_t)modeFromName(mode));
    w.u8((uint8_t)feedbackFromName(fb));
    w.ledsets(leds, nl);
    if (!t.all && t.n == 0) {
      // nobody armed: tell everyone to disarm, nothing to confirm
      Writer w2;
      startHeader(w2, FT_ARM, (uint16_t)round, s);
      w2.u8(1);
      w2.u16(0);   // bid 0 = nobody (every buzzer disarms)
      copyOff = w2.n;
      w2.u16(0);
      w2.u8((uint8_t)modeFromName(mode));
      w2.u8((uint8_t)feedbackFromName(fb));
      w2.ledsets(leds, nl);
      send(w2.buf, w2.n);
      emptyDelivery();
      return;
    }
    Out* o = addOut(FT_ARM, w, s, id, t, now);
    if (o) {
      o->copyOff = copyOff;
      o->round = (uint16_t)round;
      // the first copy is sent by addOut before copyOff was known: copy 0 already has value 0 there
    }
    return;
  }
  if (cmd == "lock" || cmd == "identify" || cmd == "sleep" || cmd == "led") {
    long long round = 0;
    LedSet leds[MAX_LEDSET];
    uint8_t nl = 0;
    if (cmd == "lock" && !getInt(c, "round", round, 1, 65535, true, 0)) { bad("round 1-65535"); return; }
    if (cmd == "led" && (!parseLeds(c.get("leds"), leds, nl) || nl == 0)) { bad("leds"); return; }
    if (!parseTargets(c.get("to"), t)) { bad("to"); return; }
    if (!t.all && t.n == 0) { ok(id); emptyDelivery(); return; }
    if (!room(1)) { err(id, "busy", "radio queue full"); return; }
    ok(id);
    uint8_t type = cmd == "lock" ? FT_LOCK : cmd == "identify" ? FT_IDENTIFY : cmd == "sleep" ? FT_SLEEP : FT_LED;
    Writer w;
    uint16_t s = seq_++;
    startHeader(w, type, (uint16_t)round, s);
    w.targets(t);
    if (type == FT_LED) w.ledsets(leds, nl);
    addOut(type, w, s, id, t, now);
    return;
  }
  if (cmd == "reveal") {
    long long round;
    std::string right, wrong, correct;
    uint8_t rgbR[3], rgbW[3];
    if (!getInt(c, "round", round, 1, 65535, true, 0)) { bad("round 1-65535"); return; }
    if (!getStr(c, "right", right, false, "#00FF00") || !parseColor(right, rgbR)) { bad("right"); return; }
    if (!getStr(c, "wrong", wrong, false, "#FF0000") || !parseColor(wrong, rgbW)) { bad("wrong"); return; }
    if (!getStr(c, "correct", correct, true, "") || btnFromName(correct) < 0) { bad("correct"); return; }
    std::vector<std::pair<uint16_t, uint8_t>> picks;
    const JVal* p = c.get("picks");
    if (p && p->k != JVal::NUL) {
      if (p->k != JVal::OBJ) { bad("picks"); return; }
      for (const auto& kv : p->o) {
        char* end = nullptr;
        long b = strtol(kv.first.c_str(), &end, 10);
        int btn = kv.second.isStr() ? btnFromName(kv.second.s) : -1;
        if (!end || *end || b < 1 || b > 65534 || btn < 0) { bad("picks"); return; }
        picks.emplace_back((uint16_t)b, (uint8_t)btn);
      }
    }
    size_t parts = picks.empty() ? 1 : (picks.size() + REVEAL_PER_FRAME - 1) / REVEAL_PER_FRAME;
    if (!room(parts)) { err(id, "busy", "radio queue full"); return; }
    ok(id);
    for (size_t part = 0; part < parts; part++) {
      Writer w;
      uint16_t s = seq_++;
      startHeader(w, FT_REVEAL, (uint16_t)round, s);
      w.u8((uint8_t)btnFromName(correct));
      w.bytes(rgbR, 3);
      w.bytes(rgbW, 3);
      size_t from = part * REVEAL_PER_FRAME, to = std::min(picks.size(), from + REVEAL_PER_FRAME);
      w.u8((uint8_t)(to - from));
      for (size_t i = from; i < to; i++) { w.u16(picks[i].first); w.u8(picks[i].second); }
      addOut(FT_REVEAL, w, s, id, Targets(), now);
    }
    return;
  }
  if (cmd == "pair_mode") {
    const JVal* on = c.get("on");
    long long secs;
    if (!on || on->k != JVal::BOOL) { bad("on"); return; }
    if (!getInt(c, "s", secs, 1, 3600, false, 120)) { bad("s 1-3600"); return; }
    pairOpen_ = on->b;
    pairUntil_ = now + (uint64_t)secs * SEC;
    ok(id);
    sendBeacon(now);
    return;
  }
  if (cmd == "assign" || cmd == "unassign") {
    std::string macs, color;
    uint8_t m[6], rgb[3];
    long long bid = 0;
    if (!getStr(c, "mac", macs, true, "") || !strToMac(macs, m)) { bad("mac"); return; }
    if (cmd == "assign") {
      if (!getInt(c, "bid", bid, 1, 65534, true, 0)) { bad("bid 1-65534"); return; }
      if (!getStr(c, "color", color, false, "#FFFFFF") || !parseColor(color, rgb)) { bad("color"); return; }
    } else {
      Buz* b = find(m);
      bid = b ? b->bid : 0;
    }
    if (!room(1)) { err(id, "busy", "radio queue full"); return; }
    ok(id);
    Writer w;
    uint16_t s = seq_++;
    uint8_t type = cmd == "assign" ? FT_ASSIGN : FT_UNASSIGN;
    startHeader(w, type, 0, s);
    w.bytes(m, 6);
    if (type == FT_ASSIGN) {
      w.u16((uint16_t)bid);
      w.bytes(rgb, 3);
      w.u8(ch_);
    }
    // byMac must be set before the first send/ready check, so build the entry by hand
    Out o;
    o.type = type;
    o.frame.assign(w.buf, w.buf + w.n);
    o.seq = s;
    o.cmdId = id;
    o.all = false;
    if (bid) o.expect.push_back((uint16_t)bid);
    o.byMac = true;
    memcpy(o.mac, m, 6);
    o.macBid = (uint16_t)bid;
    o.first = now;
    for (auto& old : out_) {
      if (!old.done && old.type == type && old.byMac && macEq(old.mac, m)) {
        old.ready = true;
        old.done = true;
        reportGroup(old.cmdId);
      }
    }
    out_.push_back(o);
    sendOut(out_.back(), now);
    return;
  }
  if (cmd == "set_channel") {
    long long ch;
    if (!getInt(c, "ch", ch, 1, 13, true, 0)) { bad("ch 1-13"); return; }
    if (chOkId_ >= 0) { err(id, "busy", "channel change already running"); return; }
    if (ch == ch_) { ok(id); return; }
    if (!room(1)) { err(id, "busy", "radio queue full"); return; }
    Writer w;
    uint16_t s = seq_++;
    startHeader(w, FT_SET_CHANNEL, 0, s);
    w.u8((uint8_t)ch);
    size_t afterOff = w.n;
    w.u16((uint16_t)(CHANNEL_SWITCH_AFTER / MS));
    Out* o = addOut(FT_SET_CHANNEL, w, s, -1, Targets(), now);
    if (o) {
      o->afterOff = afterOff;
      o->switchAt = now + CHANNEL_SWITCH_AFTER;
      o->newCh = (uint8_t)ch;
    }
    chOkId_ = id;   // "ok" comes after the switch
    return;
  }
  if (cmd == "range_test") {
    long long bid, secs;
    if (!getInt(c, "bid", bid, 1, 65534, true, 0)) { bad("bid"); return; }
    if (!getInt(c, "s", secs, 0, 120, false, 30)) { bad("s 0-120"); return; }
    range_ = Range();
    if (secs > 0) {
      range_.on = true;
      range_.bid = (uint16_t)bid;
      range_.end = now + (uint64_t)secs * SEC;
      range_.nextPing = now;
      range_.nextReport = now + SEC;
    }
    ok(id);
    return;
  }
  if (cmd == "fw_update") {
    std::string fw, url, sha, sig, ssid, pass;
    long long size;
    uint8_t shaB[32], sigB[64];
    size_t sigLen = 0;
    if (!parseTargets(c.get("to"), t)) { bad("to"); return; }
    if (!getStr(c, "fw", fw, true, "") || fw.empty() || fw.size() > 32) { bad("fw"); return; }
    if (!getStr(c, "url", url, true, "") || url.size() < 8 || url.size() > 200) { bad("url"); return; }
    if (!getInt(c, "size", size, 1, 4 * 1024 * 1024, true, 0)) { bad("size"); return; }
    if (!getStr(c, "sha256", sha, true, "") || !hexToBytes(sha, shaB, 32)) { bad("sha256"); return; }
    if (!getStr(c, "sig", sig, true, "") || !base64Decode(sig, sigB, 64, &sigLen) || sigLen != 64) {
      bad("sig (base64 of 64 bytes r||s)");
      return;
    }
    if (!getStr(c, "ssid", ssid, true, "") || ssid.empty() || ssid.size() > 32) { bad("ssid"); return; }
    if (!getStr(c, "pass", pass, false, "") || pass.size() > 64) { bad("pass"); return; }
    std::vector<uint8_t> blob;
    tlvStr(blob, 1, fw);
    tlvStr(blob, 2, url);
    uint8_t sz[4] = {(uint8_t)size, (uint8_t)(size >> 8), (uint8_t)(size >> 16), (uint8_t)(size >> 24)};
    tlvBytes(blob, 3, sz, 4);
    tlvBytes(blob, 4, shaB, 32);
    tlvBytes(blob, 5, sigB, 64);
    tlvStr(blob, 6, ssid);
    tlvStr(blob, 7, pass);
    size_t parts = (blob.size() + FW_CHUNK - 1) / FW_CHUNK;
    if (!t.all && t.n == 0) { ok(id); emptyDelivery(); return; }
    if (!room(parts)) { err(id, "busy", "radio queue full"); return; }
    ok(id);
    uint16_t upd = ++fwUpdId_;
    for (size_t part = 0; part < parts; part++) {
      Writer w;
      uint16_t s = seq_++;
      startHeader(w, FT_FW_UPDATE, 0, s);
      w.targets(t);
      w.u16(upd);
      w.u8((uint8_t)part);
      w.u8((uint8_t)parts);
      size_t from = part * FW_CHUNK, len = std::min(FW_CHUNK, blob.size() - from);
      w.u8((uint8_t)len);
      w.bytes(blob.data() + from, len);
      addOut(FT_FW_UPDATE, w, s, id, t, now);
    }
    return;
  }
  err(id, "unknown_cmd", cmd);
}

// ---------------------------------------------------------------------------------------------- radio out

void HubCore::startHeader(Writer& w, uint8_t type, uint16_t round, uint16_t seq) {
  Header h;
  h.type = type;
  h.seq = seq;
  h.bid = 0;
  h.round = round;
  h.boot = (uint16_t)boot_;
  w.header(h);
}

HubCore::Out* HubCore::addOut(uint8_t type, const Writer& w, uint16_t seq, long long cmdId, const Targets& t,
                              uint64_t now) {
  Out o;
  o.type = type;
  o.frame.assign(w.buf, w.buf + w.n);
  o.seq = seq;
  o.cmdId = cmdId;
  o.all = t.all;
  o.first = now;
  if (t.all) {
    for (const auto& b : buz_)
      if (b.bid && !b.lost && !contains(o.expect, b.bid)) o.expect.push_back(b.bid);
  } else {
    for (uint8_t i = 0; i < t.n; i++)
      if (!contains(o.expect, t.bids[i])) o.expect.push_back(t.bids[i]);
  }
  // a newer command of the same kind replaces older ones for the same buzzers
  for (auto& old : out_) {
    if (old.done || old.type != type || (cmdId >= 0 && old.cmdId == cmdId)) continue;
    if (t.all) {
      old.ready = true;
      old.done = true;
    } else {
      std::vector<uint16_t> keep;
      for (uint16_t b : old.expect)
        if (!contains(o.expect, b) || contains(old.acked, b)) keep.push_back(b);
      old.expect = keep;
      if (!pending(old)) {
        old.ready = true;
        old.done = true;
      }
    }
    if (old.ready) reportGroup(old.cmdId);
  }
  out_.push_back(o);
  Out& ref = out_.back();
  sendOut(ref, now);
  checkReady(ref, now);
  return &out_.back();
}

bool HubCore::pending(const Out& o) const {
  if (o.byMac) return !o.macAcked;
  for (uint16_t b : o.expect)
    if (!contains(o.acked, b)) return true;
  return false;
}

bool HubCore::send(const uint8_t* d, size_t n) {
  if (!io_.radioSend(d, n)) return false;
  sendNo_++;
  return true;
}

void HubCore::onSendDone(uint32_t sendNo, uint64_t t) {
  while (!armStamps_.empty() && (int32_t)(armStamps_.front().no - sendNo) < 0) armStamps_.pop_front();
  if (armStamps_.empty() || armStamps_.front().no != sendNo) return;
  ArmStamp s = armStamps_.front();
  armStamps_.pop_front();
  // sanity: a "done" before the call or long after it means the counting slipped; keep the call time then
  if (t < s.call || t - s.call > ARM_DONE_MAX) return;
  for (auto& rt : rt_)
    if (rt.round == s.round && s.copy < rt.sent.size()) rt.sent[s.copy] = t;
}

void HubCore::sendOut(Out& o, uint64_t now) {
  int stampCopy = -1;
  uint16_t stampRound = 0;
  if (o.type == FT_ARM && o.copyOff) {
    uint16_t copy = (uint16_t)std::min<uint32_t>(o.sends, 65535);
    o.frame[o.copyOff] = (uint8_t)copy;
    o.frame[o.copyOff + 1] = (uint8_t)(copy >> 8);
    for (auto& rt : rt_)
      if (rt.round == o.round && rt.sent.size() == copy) {
        rt.sent.push_back(now);
        stampCopy = copy;
        stampRound = o.round;
      }
  } else if (o.type == FT_ARM && o.sends == 0) {
    // first copy (sent from addOut before copyOff was stored): copy number 0
    if (rt_[0].round != 0 && rt_[0].sent.empty()) {
      rt_[0].sent.push_back(now);
      stampCopy = 0;
      stampRound = rt_[0].round;
    }
  }
  if (o.type == FT_SET_CHANNEL && o.afterOff) {
    uint64_t left = o.switchAt > now ? (o.switchAt - now) / MS : 0;
    o.frame[o.afterOff] = (uint8_t)left;
    o.frame[o.afterOff + 1] = (uint8_t)(left >> 8);
  }
  if (send(o.frame.data(), o.frame.size()) && stampCopy >= 0) {
    armStamps_.push_back({sendNo_, stampRound, (uint16_t)stampCopy, now});
    if (armStamps_.size() > 64) armStamps_.pop_front();
  }
  o.sends++;
  o.next = now + (o.ready ? RESEND_SLOW : RESEND_FAST);
}

void HubCore::checkReady(Out& o, uint64_t now) {
  if (o.ready || o.type == FT_SET_CHANNEL) return;
  if (!pending(o) || now - o.first >= DELIVERY_AFTER) {
    o.ready = true;
    reportGroup(o.cmdId);
  }
}

void HubCore::reportGroup(long long cmdId) {
  if (cmdId < 0) return;
  std::vector<Out*> g;
  for (auto& o : out_)
    if (o.cmdId == cmdId) g.push_back(&o);
  if (g.empty()) return;
  for (Out* o : g)
    if (!o->ready || o->reported) return;
  std::vector<uint16_t> expect = g[0]->expect, acked, missing;
  for (uint16_t b : expect) {
    bool all = true;
    for (Out* o : g) {
      bool got = o->byMac ? o->macAcked : contains(o->acked, b);
      if (!got) all = false;
    }
    (all ? acked : missing).push_back(b);
  }
  // buzzers outside the expected list that confirmed every part (e.g. "all" + a buzzer heard late)
  if (!g[0]->byMac) {
    for (uint16_t b : g[0]->acked) {
      if (contains(expect, b)) continue;
      bool all = true;
      for (Out* o : g)
        if (!contains(o->acked, b)) all = false;
      if (all) acked.push_back(b);
    }
  }
  std::sort(acked.begin(), acked.end());
  std::sort(missing.begin(), missing.end());
  size_t omA = 0, omM = 0;
  JObj o = ev("delivery", true);
  o.num("id", cmdId).raw("acked", listCut(acked, omA)).raw("missing", listCut(missing, omM));
  if (omA) o.num("acked_more", (long long)omA);
  if (omM) o.num("missing_more", (long long)omM);
  emit(o, true);
  for (Out* x : g) x->reported = true;
}

void HubCore::sendAck(const uint8_t mac[6], uint16_t ref, uint64_t now) {
  (void)now;
  Writer w;
  startHeader(w, FT_ACK, 0, 0);
  w.bytes(mac, 6);
  w.u16(ref);
  w.u8(0);
  send(w.buf, w.n);
}

void HubCore::sendBeacon(uint64_t now) {
  Writer w;
  startHeader(w, FT_BEACON, rt_[0].round, 0);
  w.u8(ch_);
  w.u8(pairOpen_ ? 1 : 0);
  w.u32((uint32_t)((now - start_) / MS));
  send(w.buf, w.n);
  nextBeacon_ = now + BEACON_EVERY;
}

// ---------------------------------------------------------------------------------------------- radio in

HubCore::Buz* HubCore::find(const uint8_t mac[6]) {
  for (auto& b : buz_)
    if (macEq(b.mac, mac)) return &b;
  return nullptr;
}

HubCore::Buz& HubCore::touch(const uint8_t mac[6], uint16_t bid, int rssi, uint64_t now) {
  Buz* b = find(mac);
  if (!b) {
    if (buz_.size() >= MAX_BUZZERS) {
      auto oldest = std::min_element(buz_.begin(), buz_.end(),
                                     [](const Buz& x, const Buz& y) { return x.lastSeen < y.lastSeen; });
      buz_.erase(oldest);
    }
    buz_.emplace_back();
    b = &buz_.back();
    memcpy(b->mac, mac, 6);
  }
  b->bid = bid;
  b->lastSeen = now;
  b->rssi = rssi;
  if (b->lost) {
    b->lost = false;
    if (b->bid) emit(ev("buzzer_back", true).num("bid", b->bid).str("mac", macToStr(b->mac)), true);
  }
  return *b;
}

bool HubCore::seenFrame(Buz& b, const Header& h) {
  if (!b.bootKnown || b.boot != h.boot) {
    b.bootKnown = true;
    b.boot = h.boot;
    b.seqs.clear();
    b.presses.clear();   // the buzzer restarted: its press numbers start again
  }
  if (std::find(b.seqs.begin(), b.seqs.end(), h.seq) != b.seqs.end()) return true;
  b.seqs.push_back(h.seq);
  if (b.seqs.size() > 64) b.seqs.pop_front();
  return false;
}

void HubCore::handleAck(const uint8_t mac[6], const Header& h, Reader& r, uint64_t now) {
  uint8_t target[6];
  r.bytes(target, 6);
  uint16_t ref = r.u16();
  r.u8();
  if (r.bad() || !macEq(target, mac_)) return;
  for (auto& o : out_) {
    if (o.seq != ref || o.done) continue;
    if (o.byMac) {
      if (!macEq(o.mac, mac) || o.macAcked) continue;
      o.macAcked = true;
      if (o.type == FT_ASSIGN) {
        if (Buz* b = find(mac)) b->bid = o.macBid;
        emit(ev("assigned", true).str("mac", macToStr(mac)).num("bid", o.macBid), true);
      } else if (Buz* b = find(mac)) {
        b->bid = 0;
      }
    } else if (h.bid && !contains(o.acked, h.bid)) {
      o.acked.push_back(h.bid);
    }
    checkReady(o, now);
  }
}

void HubCore::onRadio(const uint8_t mac[6], const uint8_t* d, size_t n, int rssi, uint64_t now) {
  Reader r(d, n);
  Header h;
  if (!r.header(h)) return;
  switch (h.type) {
    case FT_ACK: {
      touch(mac, h.bid, rssi, now);
      handleAck(mac, h, r, now);
      return;
    }
    case FT_PRESS: {
      uint8_t btn = r.u8();
      uint16_t copy = r.u16();
      uint32_t elapsed = r.u32();
      uint16_t pressNo = r.u16();
      if (r.bad()) return;
      Buz& b = touch(mac, h.bid, rssi, now);
      bool dup = seenFrame(b, h);
      if (!dup && h.round) {
        uint32_t key = ((uint32_t)h.round << 16) | pressNo;
        if (std::find(b.presses.begin(), b.presses.end(), key) != b.presses.end()) dup = true;
        else {
          b.presses.push_back(key);
          if (b.presses.size() > 64) b.presses.pop_front();
        }
      }
      if (!dup) {
        JObj o = ev("press", true);
        o.num("bid", h.bid).str("mac", macToStr(mac)).num("round", h.round);
        const char* bn = btnName(btn);
        if (bn) o.str("btn", bn);
        else o.str("btn", "btn" + std::to_string(btn));
        bool timed = false;
        if (h.round) {
          for (const auto& rt : rt_) {
            if (rt.round == h.round && copy < rt.sent.size()) {
              o.num("t_us", (long long)(rt.sent[copy] - rt.sent[0]) + (long long)elapsed);
              timed = true;
              break;
            }
          }
        }
        if (!timed) o.null("t_us");
        o.num("press_no", h.round ? pressNo : (long long)++b.round0);
        o.num("rssi", rssi);
        emit(o, true);
      }
      sendAck(mac, h.seq, now);   // only after the event is written (A5: no losses)
      return;
    }
    case FT_PAIR_REQ: {
      std::string fw = r.str();
      uint8_t mask = r.u8();
      uint8_t leds = r.u8();
      if (r.bad()) return;
      Buz& b = touch(mac, h.bid, rssi, now);
      b.fw = fw;
      if (!seenFrame(b, h)) {
        std::string btns = "[";
        for (uint8_t i = 0; i < 8; i++) {
          if (!(mask & (1 << i))) continue;
          if (btns.size() > 1) btns += ',';
          const char* bn = btnName(i);
          btns += jsonEscape(bn ? bn : ("btn" + std::to_string(i)));
        }
        btns += "]";
        emit(ev("pair_req", true).str("mac", macToStr(mac)).num("bid", h.bid).str("fw", fw).raw("btns", btns).num("leds", leds),
             true);
      }
      sendAck(mac, h.seq, now);
      return;
    }
    case FT_STATUS: {
      uint16_t mv = r.u16();
      int8_t rb = (int8_t)r.u8();
      uint32_t up = r.u32();
      std::string fw = r.str();
      if (r.bad()) return;
      Buz& b = touch(mac, h.bid, rssi, now);
      b.batMv = mv;
      b.rssiB = rb;
      b.upS = up;
      b.fw = fw;
      int pct = batteryPercent(mv);
      if (!b.bid) return;
      if (!b.statusFwd || now - b.lastStatusFwd >= (uint64_t)statusS_ * SEC || pct - b.lastPctFwd >= 5 ||
          b.lastPctFwd - pct >= 5) {
        b.statusFwd = true;
        b.lastStatusFwd = now;
        b.lastPctFwd = pct;
        emit(ev("status", true)
                 .num("bid", b.bid)
                 .str("mac", macToStr(mac))
                 .num("bat_pct", pct)
                 .num("bat_mv", mv)
                 .num("rssi", rssi)
                 .num("rssi_b", rb)
                 .str("fw", fw)
                 .num("up_s", up),
             true);
      }
      return;
    }
    case FT_FW_RESULT: {
      uint8_t state = r.u8(), pct = r.u8(), e = r.u8();
      std::string fw = r.str();
      if (r.bad()) return;
      Buz& b = touch(mac, h.bid, rssi, now);
      b.fw = fw;
      if (!seenFrame(b, h)) {
        emit(ev("fw", true)
                 .num("bid", h.bid)
                 .str("state", fwStateName(state))
                 .num("pct", pct)
                 .str("fw", fw)
                 .str("err", fwErrName(e)),
             true);
      }
      sendAck(mac, h.seq, now);
      return;
    }
    case FT_PONG: {
      uint16_t counter = r.u16();
      int8_t rb = (int8_t)r.u8();
      (void)counter;
      if (r.bad()) return;
      touch(mac, h.bid, rssi, now);
      if (range_.on && h.bid == range_.bid) {
        range_.got++;
        range_.rssi = rssi;
        range_.rssiB = rb;
        if (range_.rssiN == 0 || rssi < range_.rssiMin) range_.rssiMin = rssi;
        range_.rssiSum += rssi;
        range_.rssiN++;
      }
      return;
    }
    default:
      return;   // hub-to-buzzer frames (e.g. from another hub nearby) are not for us
  }
}

// ---------------------------------------------------------------------------------------------- time

void HubCore::tick(uint64_t now) {
  if (now >= nextBeacon_) sendBeacon(now);
  if (pairOpen_ && now >= pairUntil_) pairOpen_ = false;

  if (now >= nextHb_) {
    long long seen = 0;
    for (const auto& b : buz_)
      if (b.bid && now - b.lastSeen < (uint64_t)lostS_ * SEC) seen++;
    long long active = 0;
    for (const auto& o : out_)
      if (!o.done) active++;
    emit(ev("hb", false)
             .num("n", n_)
             .num("up_s", (long long)((now - start_) / SEC))
             .num("ch", ch_)
             .num("buzzers", seen)
             .num("txq", active * 100 / (long long)MAX_OUT),
         false);
    nextHb_ += SEC;
    if (nextHb_ <= now) nextHb_ = now + SEC;
  }

  if (now >= nextLostCheck_) {
    nextLostCheck_ = now + 100 * MS;
    for (auto& b : buz_) {
      if (b.lost || !b.bid || now - b.lastSeen < (uint64_t)lostS_ * SEC) continue;
      b.lost = true;
      emit(ev("buzzer_lost", true)
               .num("bid", b.bid)
               .str("mac", macToStr(b.mac))
               .num("last_seen_ms", (long long)((now - b.lastSeen) / MS)),
           true);
    }
  }

  for (size_t i = 0; i < out_.size(); i++) {
    Out& o = out_[i];
    if (o.done) continue;
    if (o.type == FT_SET_CHANNEL) {
      if (now >= o.switchAt) {
        ch_ = o.newCh;
        io_.setChannel(ch_);
        o.ready = true;
        o.done = true;
        if (chOkId_ >= 0) ok(chOkId_);
        chOkId_ = -1;
        sendBeacon(now);
        continue;
      }
    } else {
      checkReady(o, now);
      if (o.ready && !pending(o)) { o.done = true; continue; }
      if (now - o.first >= GIVE_UP) { o.done = true; continue; }
    }
    if (now >= o.next) sendOut(o, now);
  }

  if (range_.on) {
    if (now >= range_.nextPing) {
      Writer w;
      startHeader(w, FT_PING, 0, 0);
      Targets t;
      t.all = false;
      t.n = 1;
      t.bids[0] = range_.bid;
      w.targets(t);
      w.u16(++range_.counter);
      send(w.buf, w.n);
      range_.sent++;
      range_.nextPing = now + 50 * MS;
    }
    if (now >= range_.nextReport) {
      long long loss = range_.sent ? 100 - (long long)range_.got * 100 / range_.sent : 100;
      if (loss < 0) loss = 0;
      JObj o = ev("range", true);
      o.num("bid", range_.bid).num("rssi", range_.rssi).num("rssi_b", range_.rssiB).num("loss_pct", loss);
      if (range_.rssiN) {
        // average rounded to the nearest dBm (values are negative)
        long long n = range_.rssiN, s = range_.rssiSum;
        long long avg = s >= 0 ? (s + n / 2) / n : -((-s + n / 2) / n);
        o.num("rssi_min", range_.rssiMin).num("rssi_avg", avg);
      } else {
        o.null("rssi_min").null("rssi_avg");   // no answer this second
      }
      emit(o, true);
      range_.sent = range_.got = 0;
      range_.rssiSum = 0;
      range_.rssiN = 0;
      range_.nextReport = now + SEC;
      if (now >= range_.end) range_.on = false;
    }
  }
}

}  // namespace gsb
