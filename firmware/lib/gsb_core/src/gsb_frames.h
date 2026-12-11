// ESP-NOW frame format between the hub radio and the buzzers (PROTOCOL.md part B).
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace gsb {

constexpr uint8_t FRAME_MAGIC = 0x47;
constexpr uint8_t FRAME_VER = 1;
constexpr size_t FRAME_HDR = 12;
constexpr size_t FRAME_MAX = 250;   // ESP-NOW payload limit
constexpr uint16_t BID_ALL = 0xFFFF;
constexpr uint8_t MAX_TARGETS = 64; // bids in one frame's target list
constexpr uint8_t MAX_LEDSET = 8;   // LED entries in one frame

enum FrameType : uint8_t {
  FT_BEACON = 0x01,
  FT_PAIR_REQ = 0x02,
  FT_ASSIGN = 0x03,
  FT_ACK = 0x04,
  FT_ARM = 0x05,
  FT_PRESS = 0x06,
  FT_LOCK = 0x07,
  FT_LED = 0x08,
  FT_REVEAL = 0x09,
  FT_STATUS = 0x0A,
  FT_SET_CHANNEL = 0x0B,
  FT_PING = 0x0C,
  FT_SLEEP = 0x0D,
  FT_IDENTIFY = 0x0E,
  FT_CONFIG = 0x0F,
  FT_UNASSIGN = 0x10,
  FT_FW_UPDATE = 0x11,
  FT_FW_RESULT = 0x12,
  FT_PONG = 0x13,
};

enum Mode : uint8_t { MODE_BUZZ = 0, MODE_CHOICE = 1, MODE_TRUEFALSE = 2 };
enum Feedback : uint8_t { FB_NONE = 0, FB_FLASH = 1, FB_HOLD = 2 };
enum Fx : uint8_t { FX_OFF = 0, FX_SOLID = 1, FX_BLINK = 2, FX_PULSE = 3, FX_AUTO = 4 };
enum FwState : uint8_t { FWS_ACCEPTED = 0, FWS_DOWNLOADING = 1, FWS_DONE = 2, FWS_FAILED = 3 };
enum FwErr : uint8_t {
  FWE_NONE = 0, FWE_LOW_BATTERY = 1, FWE_HASH = 2, FWE_SIG = 3, FWE_HTTP = 4, FWE_WIFI = 5,
  FWE_NO_KEY = 6, FWE_BAD_REQUEST = 7, FWE_FLASH = 8
};
const char* fwStateName(uint8_t s);
const char* fwErrName(uint8_t e);
const char* modeName(uint8_t m);
const char* feedbackName(uint8_t f);
const char* fxName(uint8_t f);
int modeFromName(const std::string& s);
int feedbackFromName(const std::string& s);
int fxFromName(const std::string& s);

struct Header {
  uint8_t type = 0;
  uint8_t flags = 0;
  uint16_t seq = 0;
  uint16_t bid = 0;    // sender's id (buzzer) / unused by the hub
  uint16_t round = 0;
  uint16_t boot = 0;   // random per boot of the sender: (boot, seq) identifies a frame
};

struct Targets {
  bool all = true;
  uint8_t n = 0;
  uint16_t bids[MAX_TARGETS];
  bool has(uint16_t bid) const;
};

struct LedSet {
  uint8_t i = 0;
  uint8_t rgb[3] = {0, 0, 0};
  uint8_t fx = FX_SOLID;
  uint16_t ms = 0;    // period for blink/pulse, 0 = default
};

class Writer {
 public:
  uint8_t buf[FRAME_MAX];
  size_t n = 0;
  bool overflow = false;
  void u8(uint8_t v);
  void u16(uint16_t v);
  void u32(uint32_t v);
  void bytes(const uint8_t* p, size_t len);
  void str(const std::string& s);   // u8 length + bytes (cut at 255)
  void header(const Header& h);
  void targets(const Targets& t);
  void ledsets(const LedSet* l, uint8_t count);
};

class Reader {
 public:
  Reader(const uint8_t* p, size_t n) : p_(p), n_(n) {}
  uint8_t u8();
  uint16_t u16();
  uint32_t u32();
  void bytes(uint8_t* out, size_t len);
  std::string str();
  bool header(Header& h);                       // false = not ours (bad magic/version/length)
  void targets(Targets& t);
  uint8_t ledsets(LedSet* out, uint8_t cap);    // returns count
  bool bad() const { return bad_; }
  size_t left() const { return bad_ ? 0 : n_ - i_; }
  size_t pos() const { return i_; }

 private:
  const uint8_t* p_;
  size_t n_;
  size_t i_ = 0;
  bool bad_ = false;
};

}  // namespace gsb
