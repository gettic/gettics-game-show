#include "gsb_util.h"

#include <cstdio>
#include <cstring>

namespace gsb {

static const char* const BTN_NAMES[BTN_COUNT] = {"dome", "A", "B", "C", "D"};

// ESP-NOW = 802.11 action frame (frame control 0xD0), 24-byte header (sender = address 2 at byte 10), then
// category 127 (vendor specific), Espressif OUI 18:FE:34, 4 random bytes, and a vendor element
// (id 0xDD, length, OUI 18:FE:34, type 4 = ESP-NOW, version, body).
bool espNowSender(const uint8_t* f, size_t len, uint8_t src[6]) {
  if (!f || len < 39) return false;
  if (f[0] != 0xD0) return false;
  if (f[24] != 0x7F || f[25] != 0x18 || f[26] != 0xFE || f[27] != 0x34) return false;
  if (f[32] != 0xDD || f[34] != 0x18 || f[35] != 0xFE || f[36] != 0x34 || f[37] != 0x04) return false;
  memcpy(src, f + 10, 6);
  return true;
}

void RssiBySender::put(const uint8_t m[6], int8_t r) {
  for (int i = 0; i < N; i++)
    if (used[i] && memcmp(mac[i], m, 6) == 0) {
      rssi[i] = r;
      return;
    }
  memcpy(mac[next], m, 6);
  rssi[next] = r;
  used[next] = true;
  next = (next + 1) % N;
}

int8_t RssiBySender::get(const uint8_t m[6]) const {
  for (int i = 0; i < N; i++)
    if (used[i] && memcmp(mac[i], m, 6) == 0) return rssi[i];
  return 0;
}

const char* btnName(uint8_t b) { return b < BTN_COUNT ? BTN_NAMES[b] : nullptr; }

int btnFromName(const std::string& s) {
  for (int i = 0; i < BTN_COUNT; i++)
    if (s == BTN_NAMES[i]) return i;
  return -1;
}

uint8_t ledOfButton(uint8_t btn) {
  if (btn == BTN_DOME) return LED_DOME;
  if (btn >= BTN_A && btn <= BTN_D) return (uint8_t)(LED_A + (btn - BTN_A));
  return LED_NONE;
}

int ledFromName(const std::string& s) {
  if (s == "band") return LED_BAND;
  int b = btnFromName(s);
  return b < 0 ? -1 : ledOfButton((uint8_t)b);
}

std::string macToStr(const uint8_t m[6]) {
  char b[18];
  snprintf(b, sizeof b, "%02X:%02X:%02X:%02X:%02X:%02X", m[0], m[1], m[2], m[3], m[4], m[5]);
  return b;
}

static int hexv(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

bool strToMac(const std::string& s, uint8_t out[6]) {
  if (s.size() != 17) return false;
  for (int i = 0; i < 6; i++) {
    int h = hexv(s[i * 3]), l = hexv(s[i * 3 + 1]);
    if (h < 0 || l < 0) return false;
    if (i < 5 && s[i * 3 + 2] != ':') return false;
    out[i] = (uint8_t)(h * 16 + l);
  }
  return true;
}

bool macEq(const uint8_t a[6], const uint8_t b[6]) { return memcmp(a, b, 6) == 0; }

bool hexToBytes(const std::string& s, uint8_t* out, size_t n) {
  if (s.size() != n * 2) return false;
  for (size_t i = 0; i < n; i++) {
    int h = hexv(s[i * 2]), l = hexv(s[i * 2 + 1]);
    if (h < 0 || l < 0) return false;
    out[i] = (uint8_t)(h * 16 + l);
  }
  return true;
}

bool parseColor(const std::string& s, uint8_t rgb[3]) {
  if (s.size() != 7 || s[0] != '#') return false;
  return hexToBytes(s.substr(1), rgb, 3);
}

std::string colorToStr(const uint8_t rgb[3]) {
  char b[8];
  snprintf(b, sizeof b, "#%02X%02X%02X", rgb[0], rgb[1], rgb[2]);
  return b;
}

std::string hex32(uint32_t v) {
  char b[9];
  snprintf(b, sizeof b, "%08x", (unsigned)v);
  return b;
}

static int b64v(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+' || c == '-') return 62;
  if (c == '/' || c == '_') return 63;
  return -1;
}

bool base64Decode(const std::string& s, uint8_t* out, size_t cap, size_t* outLen) {
  uint32_t acc = 0;
  int bits = 0;
  size_t n = 0;
  for (char c : s) {
    if (c == '=') break;
    int v = b64v(c);
    if (v < 0) return false;
    acc = (acc << 6) | (uint32_t)v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      if (n >= cap) return false;
      out[n++] = (uint8_t)(acc >> bits);
    }
  }
  *outLen = n;
  return true;
}

uint8_t batteryPercent(uint16_t mv) {
  static const uint16_t MV[] = {3300, 3600, 3700, 3750, 3790, 3820, 3870, 3920, 3980, 4060, 4150};
  static const uint8_t PCT[] = {0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100};
  const int n = sizeof(MV) / sizeof(MV[0]);
  if (mv <= MV[0]) return 0;
  if (mv >= MV[n - 1]) return 100;
  for (int i = 1; i < n; i++) {
    if (mv <= MV[i]) {
      uint32_t span = MV[i] - MV[i - 1];
      return (uint8_t)(PCT[i - 1] + (uint32_t)(mv - MV[i - 1]) * (PCT[i] - PCT[i - 1]) / span);
    }
  }
  return 100;
}

}  // namespace gsb
