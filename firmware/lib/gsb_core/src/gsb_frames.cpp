#include "gsb_frames.h"

#include <cstring>

namespace gsb {

static const char* pick(const char* const* names, size_t count, uint8_t v) {
  return v < count ? names[v] : "unknown";
}
static int find(const char* const* names, size_t count, const std::string& s) {
  for (size_t i = 0; i < count; i++)
    if (s == names[i]) return (int)i;
  return -1;
}

static const char* const FWS[] = {"accepted", "downloading", "done", "failed"};
static const char* const FWE[] = {"",     "low_battery", "hash",   "sig",  "http",
                                  "wifi", "no_key",      "bad_request", "flash"};
static const char* const MODES[] = {"buzz", "choice", "truefalse"};
static const char* const FBS[] = {"none", "flash", "hold"};
static const char* const FXS[] = {"off", "solid", "blink", "pulse", "auto"};

const char* fwStateName(uint8_t s) { return pick(FWS, 4, s); }
const char* fwErrName(uint8_t e) { return pick(FWE, 9, e); }
const char* modeName(uint8_t m) { return pick(MODES, 3, m); }
const char* feedbackName(uint8_t f) { return pick(FBS, 3, f); }
const char* fxName(uint8_t f) { return pick(FXS, 5, f); }
int modeFromName(const std::string& s) { return find(MODES, 3, s); }
int feedbackFromName(const std::string& s) { return find(FBS, 3, s); }
int fxFromName(const std::string& s) { return find(FXS, 5, s); }

bool Targets::has(uint16_t bid) const {
  if (all) return true;
  for (uint8_t i = 0; i < n; i++)
    if (bids[i] == bid) return true;
  return false;
}

void Writer::u8(uint8_t v) {
  if (n + 1 > FRAME_MAX) { overflow = true; return; }
  buf[n++] = v;
}
void Writer::u16(uint16_t v) { u8((uint8_t)v); u8((uint8_t)(v >> 8)); }
void Writer::u32(uint32_t v) { u16((uint16_t)v); u16((uint16_t)(v >> 16)); }
void Writer::bytes(const uint8_t* p, size_t len) {
  if (n + len > FRAME_MAX) { overflow = true; return; }
  memcpy(buf + n, p, len);
  n += len;
}
void Writer::str(const std::string& s) {
  size_t len = s.size() > 255 ? 255 : s.size();
  u8((uint8_t)len);
  bytes((const uint8_t*)s.data(), len);
}
void Writer::header(const Header& h) {
  u8(FRAME_MAGIC); u8(FRAME_VER); u8(h.type); u8(h.flags);
  u16(h.seq); u16(h.bid); u16(h.round); u16(h.boot);
}
void Writer::targets(const Targets& t) {
  if (t.all) { u8(0); return; }
  u8(t.n);
  for (uint8_t i = 0; i < t.n; i++) u16(t.bids[i]);
}
void Writer::ledsets(const LedSet* l, uint8_t count) {
  u8(count);
  for (uint8_t i = 0; i < count; i++) {
    u8(l[i].i); bytes(l[i].rgb, 3); u8(l[i].fx); u16(l[i].ms);
  }
}

uint8_t Reader::u8() {
  if (bad_ || i_ + 1 > n_) { bad_ = true; return 0; }
  return p_[i_++];
}
uint16_t Reader::u16() { uint16_t lo = u8(); return (uint16_t)(lo | (u8() << 8)); }
uint32_t Reader::u32() { uint32_t lo = u16(); return lo | ((uint32_t)u16() << 16); }
void Reader::bytes(uint8_t* out, size_t len) {
  if (bad_ || i_ + len > n_) { bad_ = true; memset(out, 0, len); return; }
  memcpy(out, p_ + i_, len);
  i_ += len;
}
std::string Reader::str() {
  uint8_t len = u8();
  if (bad_ || i_ + len > n_) { bad_ = true; return ""; }
  std::string s((const char*)p_ + i_, len);
  i_ += len;
  return s;
}
bool Reader::header(Header& h) {
  if (n_ < FRAME_HDR || n_ > FRAME_MAX) return false;
  if (u8() != FRAME_MAGIC || u8() != FRAME_VER) return false;
  h.type = u8(); h.flags = u8(); h.seq = u16(); h.bid = u16(); h.round = u16(); h.boot = u16();
  return !bad_;
}
void Reader::targets(Targets& t) {
  uint8_t c = u8();
  t.all = (c == 0);
  t.n = 0;
  if (c > MAX_TARGETS) { bad_ = true; return; }
  for (uint8_t i = 0; i < c; i++) t.bids[t.n++] = u16();
}
uint8_t Reader::ledsets(LedSet* out, uint8_t cap) {
  uint8_t c = u8();
  if (c > cap) { bad_ = true; return 0; }
  for (uint8_t i = 0; i < c; i++) {
    out[i].i = u8(); bytes(out[i].rgb, 3); out[i].fx = u8(); out[i].ms = u16();
  }
  return bad_ ? 0 : c;
}

}  // namespace gsb
