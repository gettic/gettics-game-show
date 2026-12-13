// Small helpers shared by the buzzer and the hub radio. Plain C++ (no Arduino), so it also builds on the PC.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace gsb {

// Buttons: 0 = dome, 1-4 = A-D. Later variants may add more (names below are the protocol names).
constexpr uint8_t BTN_DOME = 0;
constexpr uint8_t BTN_A = 1, BTN_B = 2, BTN_C = 3, BTN_D = 4;
constexpr uint8_t BTN_COUNT = 5;
constexpr uint8_t BTN_NONE = 255;
// LED chain (PROTOCOL.md A4.2, PINS.md): 0 = main (thumb) button, 1 = glow band, 2-5 = A-D.
constexpr uint8_t LED_DOME = 0, LED_BAND = 1, LED_A = 2, LED_B = 3, LED_C = 4, LED_D = 5;
constexpr uint8_t LED_COUNT = 6;
constexpr uint8_t LED_NONE = 255;

const char* btnName(uint8_t b);              // "dome","A".."D", nullptr if unknown
int btnFromName(const std::string& s);       // -1 if unknown
uint8_t ledOfButton(uint8_t btn);            // dome -> 0, A-D -> 2-5, else LED_NONE
int ledFromName(const std::string& s);       // "dome","band","A".."D" -> index, -1 if unknown

std::string macToStr(const uint8_t m[6]);    // "AA:BB:CC:DD:EE:FF"
bool strToMac(const std::string& s, uint8_t out[6]);
bool macEq(const uint8_t a[6], const uint8_t b[6]);

bool parseColor(const std::string& s, uint8_t rgb[3]);   // "#RRGGBB"
std::string colorToStr(const uint8_t rgb[3]);

bool hexToBytes(const std::string& s, uint8_t* out, size_t n);   // exactly 2n hex chars
bool base64Decode(const std::string& s, uint8_t* out, size_t cap, size_t* outLen);
std::string hex32(uint32_t v);               // 8 lowercase hex chars

// RSSI per sender. The Wi-Fi sniffer that gives us the RSSI sees every management frame on the channel (other
// networks' beacons too), so only ESP-NOW frames count, and each reading is looked up by the sender's MAC.
// espNowSender: true if `frame` (raw 802.11 frame from the sniffer) is an ESP-NOW frame; then src = its sender.
bool espNowSender(const uint8_t* frame, size_t len, uint8_t src[6]);
struct RssiBySender {
  static constexpr int N = 8;
  uint8_t mac[N][6] = {};
  int8_t rssi[N] = {};
  bool used[N] = {};
  int next = 0;
  void put(const uint8_t m[6], int8_t r);   // newest reading for that sender
  int8_t get(const uint8_t m[6]) const;     // 0 = no reading for that sender
};

// Li-ion cell voltage -> percent (4.15 V = 100 %, 3.30 V = 0 %), piecewise linear.
uint8_t batteryPercent(uint16_t mv);
constexpr uint16_t BATTERY_EMPTY_MV = 3300;

}  // namespace gsb
