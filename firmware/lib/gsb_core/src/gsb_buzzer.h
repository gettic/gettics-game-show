// Buzzer logic (PROTOCOL.md part B), plain C++ so it runs in the PC unit tests.
// The buzzer reports EVERY press and shows what the hub radio tells it; it decides nothing about the game.
#pragma once
#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

#include "gsb_debounce.h"
#include "gsb_frames.h"
#include "gsb_util.h"

namespace gsb {

// What the buzzer keeps in flash.
struct BuzzerStore {
  uint8_t paired = 0;
  uint8_t hub[6] = {0, 0, 0, 0, 0, 0};
  uint16_t bid = 0;
  uint8_t color[3] = {255, 255, 255};
  uint8_t ch = 1;
  uint8_t bright = 64;   // brightness cap 0-255 (about 25 %)
};

struct FwRequest {
  std::string fw, url, ssid, pass;
  uint32_t size = 0;
  uint8_t sha256[32] = {0};
  uint8_t sig[64] = {0};   // ECDSA P-256 signature r||s of the sha256
};

class BuzzerIO {
 public:
  virtual ~BuzzerIO() {}
  virtual void radioSend(const uint8_t* dest, const uint8_t* data, size_t len) = 0;   // dest nullptr = broadcast
  virtual void setChannel(uint8_t ch) = 0;
  virtual void save(const BuzzerStore& s) = 0;
  virtual uint32_t random32() = 0;
  virtual void requestSleep() = 0;                          // lights off, deep sleep, wake by a dome press
  virtual void startFirmwareUpdate(const FwRequest& r) = 0; // leaves the radio, downloads, restarts
};

class BuzzerCore {
 public:
  static constexpr size_t MAX_PENDING = 16;

  BuzzerCore(BuzzerIO& io, const uint8_t mac[6], const char* fw, const BuzzerStore& st, uint64_t now);
  void onRadio(const uint8_t src[6], const uint8_t* d, size_t n, int rssi, uint64_t rx);
  // pressedMask: bit i = button i is down right now; edges: interrupt edge time per button (0 = none)
  void buttons(uint64_t now, uint8_t pressedMask, const uint64_t edges[BTN_COUNT]);
  void battery(uint16_t mv, uint64_t now);
  void tick(uint64_t now);
  void render(uint64_t now, uint8_t out[LED_COUNT][3]) const;
  void fwFailed(uint8_t err, uint64_t now);       // glue: the update failed, radio is back
  void fwUpdatedTo(const std::string& version);   // glue at boot: the last update worked

  const BuzzerStore& store() const { return st_; }
  uint16_t armedRound() const { return armed_; }
  bool sleeping() const { return sleeping_; }
  uint8_t channel() const { return ch_; }
  size_t pendingCount() const { return pend_.size(); }
  bool scanning() const { return scan_; }
  bool hubHeard() const { return heardHub_ && !scan_; }   // our hub radio was heard since boot
  uint8_t batteryPct() const { return mvAvg_ ? batteryPercent(mvAvg_) : 100; }

 private:
  struct Pend {
    uint8_t type;
    uint16_t seq;
    uint16_t round;
    uint16_t pressNo;
    bool broadcast;
    std::vector<uint8_t> frame;
    uint64_t first, next;
  };
  struct Ov {
    bool on = false;
    uint8_t rgb[3] = {0, 0, 0};
    uint8_t fx = FX_SOLID;
    uint16_t ms = 0;
  };

  void beginFrame(Writer& w, uint8_t type, uint16_t round, uint16_t seq);
  void queue(Writer& w, uint8_t type, uint16_t seq, uint16_t round, uint16_t pressNo, bool broadcast, uint64_t now);
  void sendPend(Pend& p, uint64_t now);
  void sendAck(const uint8_t to[6], uint16_t ref);
  void sendStatus(uint64_t now);
  void sendPairReq(uint64_t now);
  void sendFwResult(uint8_t state, uint8_t err, uint64_t now);
  void handlePress(uint8_t btn, uint64_t t, uint64_t now);
  bool seenHub(const Header& h);
  void resetLeds();
  void applyLeds(const LedSet* l, uint8_t n);
  void fwPart(uint16_t upd, uint8_t part, uint8_t total, const uint8_t* d, uint8_t len, uint64_t now);
  void saveIfChanged(const BuzzerStore& before);

  BuzzerIO& io_;
  uint8_t mac_[6];
  std::string fw_;
  BuzzerStore st_;
  uint8_t ch_;
  uint16_t boot_;
  uint16_t seq_;
  uint64_t boot_time_;

  Debouncer deb_[BTN_COUNT];
  bool holdDone_ = false;
  std::vector<Pend> pend_;

  bool hubBootKnown_ = false;
  uint16_t hubBoot_ = 0;
  std::deque<uint16_t> hubSeqs_;

  uint64_t lastHubBeacon_ = 0, lastAnyBeacon_ = 0, lastPairBeacon_ = 0, lastActivity_ = 0;
  struct PairHub {
    uint8_t mac[6];
    uint64_t at;
  };
  std::vector<PairHub> pairHubs_;   // hubs heard recently with pairing open
  uint64_t pairReqAt_ = 0;          // when we last asked to pair
  int rssiB_ = 0;
  bool scan_ = false;
  bool heardHub_ = false;
  uint64_t nextScan_ = 0;
  uint64_t nextStatus_ = 0;
  uint64_t chSwitchAt_ = 0;
  uint8_t chNew_ = 0;

  uint16_t armed_ = 0;
  uint64_t armRx_ = 0;
  uint16_t armCopy_ = 0;
  uint8_t mode_ = MODE_BUZZ, fb_ = FB_NONE;
  uint16_t pressCount_ = 0, press0_ = 0;
  uint8_t holdBtn_ = BTN_NONE, flashBtn_ = BTN_NONE;
  uint64_t flashUntil_ = 0;
  uint16_t revealRound_ = 0;
  uint8_t revealPick_ = BTN_NONE;

  Ov ov_[LED_COUNT];
  uint64_t identUntil_ = 0, batShowUntil_ = 0;
  bool batShown_ = false;
  uint16_t mvAvg_ = 0;
  bool lowBat_ = false;
  uint64_t sleepAt_ = 0;
  bool sleeping_ = false;

  uint16_t fwUpd_ = 0;
  uint8_t fwTotal_ = 0;
  std::vector<std::vector<uint8_t>> fwParts_;
  std::vector<bool> fwGot_;
  FwRequest fwReq_;
  bool fwReady_ = false, fwStarted_ = false;
  uint16_t fwAcceptSeq_ = 0;
  bool fwAcceptAcked_ = false;
  uint64_t fwStartAt_ = 0;
  std::string fwDone_;
};

}  // namespace gsb
