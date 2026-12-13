// Hub radio logic (PROTOCOL.md parts A and B), plain C++ so it runs in the PC unit tests.
// The hub radio only DELIVERS: it forwards every press with its corrected time, confirms and resends, removes
// duplicates, pairs, changes channel and passes LED/mode commands on. All game rules live on the Pi.
#pragma once
#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

#include "gsb_frames.h"
#include "gsb_json.h"

namespace gsb {

class HubIO {
 public:
  virtual ~HubIO() {}
  // ESP-NOW broadcast. Returns true when the frame was queued, i.e. a "send done" (HubCore::onSendDone) follows.
  virtual bool radioSend(const uint8_t* data, size_t len) = 0;
  virtual void setChannel(uint8_t ch) = 0;
  virtual void serialWrite(const std::string& line) = 0;          // one line, already ends in '\n'
  virtual uint32_t random32() = 0;
};

class HubCore {
 public:
  static constexpr int PROTO = 1;
  static constexpr size_t MAX_LINE = 512;
  static constexpr size_t RING = 256;
  static constexpr size_t MAX_OUT = 96;   // the Pi re-sends assign for every player after a reconnect
  static constexpr size_t MAX_BUZZERS = 128;

  HubCore(HubIO& io, const uint8_t mac[6], const char* fw, uint8_t channel = 1);
  void begin(uint64_t now);                                   // sends hello
  void onSerialBytes(const char* d, size_t n, uint64_t now);  // raw bytes from the Pi
  void onSerialLine(const std::string& line, uint64_t now);   // one line without '\n'
  void onRadio(const uint8_t mac[6], const uint8_t* d, size_t n, int rssi, uint64_t now);
  void tick(uint64_t now);
  // The radio finished sending queued frame number sendNo (1, 2, 3... counting the radioSend calls that returned
  // true; send-done reports come in send order). ARM copies take this as their send time (time zero), so a
  // frame that waited in the radio's queue doesn't shift the press times (PROTOCOL.md A5).
  void onSendDone(uint32_t sendNo, uint64_t t);

  uint8_t channel() const { return ch_; }
  uint32_t bootId() const { return boot_; }
  uint32_t lastEventNo() const { return n_; }
  size_t outCount() const { return out_.size(); }

 private:
  struct Buz {
    uint8_t mac[6];
    uint16_t bid = 0;
    std::string fw;
    uint64_t lastSeen = 0;
    bool lost = false;
    uint16_t batMv = 0;
    int rssi = 0;
    int rssiB = 0;
    uint32_t upS = 0;
    bool statusFwd = false;
    uint64_t lastStatusFwd = 0;
    int lastPctFwd = -100;
    bool bootKnown = false;
    uint16_t boot = 0;
    std::deque<uint16_t> seqs;      // recent (boot, seq) already handled
    std::deque<uint32_t> presses;   // recent (round << 16 | press_no) already forwarded
    uint32_t round0 = 0;            // radio-side press_no for round-0 presses (per radio boot)
  };
  struct Out {
    uint8_t type = 0;
    std::vector<uint8_t> frame;
    uint16_t seq = 0;
    long long cmdId = -1;
    bool all = true;
    std::vector<uint16_t> expect;
    std::vector<uint16_t> acked;
    bool byMac = false;
    uint8_t mac[6] = {0};
    uint16_t macBid = 0;
    bool macAcked = false;
    uint64_t first = 0;
    uint64_t next = 0;
    uint32_t sends = 0;
    bool ready = false;      // delivery result known (all confirmed or 1 s passed)
    bool reported = false;   // delivery event sent for this entry's command
    bool done = false;
    size_t copyOff = 0;      // ARM: where the copy number sits in the frame
    uint16_t round = 0;
    size_t afterOff = 0;     // SET_CHANNEL: where "switch after ms" sits
    uint64_t switchAt = 0;
    uint8_t newCh = 0;
  };
  struct RoundTimes {
    uint16_t round = 0;
    std::vector<uint64_t> sent;   // send time of each ARM copy
  };
  struct Range {
    bool on = false;
    uint16_t bid = 0;
    uint64_t end = 0, nextPing = 0, nextReport = 0;
    uint16_t counter = 0;
    uint32_t sent = 0, got = 0;
    int rssi = 0, rssiB = 0;
    int rssiMin = 0;        // this second's pongs (rssi_min / rssi_avg)
    long long rssiSum = 0;
    uint32_t rssiN = 0;
  };
  struct ArmStamp {
    uint32_t no;            // send number (see onSendDone)
    uint16_t round, copy;
    uint64_t call;          // time of the radioSend call
  };

  // serial side
  void handleCommand(const JVal& c, long long id, uint64_t now);
  JObj ev(const char* name, bool numbered);
  void emit(const JObj& o, bool numbered);
  void ok(long long id);
  void err(long long id, const char* code, const std::string& msg);
  void sendHello();
  void emitBuzzer(const Buz& b, uint64_t now);

  // radio side
  Buz* find(const uint8_t mac[6]);
  Buz& touch(const uint8_t mac[6], uint16_t bid, int rssi, uint64_t now);
  bool seenFrame(Buz& b, const Header& h);
  void sendAck(const uint8_t mac[6], uint16_t ref, uint64_t now);
  void sendBeacon(uint64_t now);
  bool send(const uint8_t* d, size_t n);   // io_.radioSend + counts queued frames
  void startHeader(Writer& w, uint8_t type, uint16_t round, uint16_t seq);
  Out* addOut(uint8_t type, const Writer& w, uint16_t seq, long long cmdId, const Targets& t, uint64_t now);
  void sendOut(Out& o, uint64_t now);
  void checkReady(Out& o, uint64_t now);
  void reportGroup(long long cmdId);
  bool pending(const Out& o) const;
  void handleAck(const uint8_t mac[6], const Header& h, Reader& r, uint64_t now);

  HubIO& io_;
  uint8_t mac_[6];
  std::string fw_;
  uint8_t ch_;
  uint32_t boot_;
  uint16_t seq_;
  uint64_t start_ = 0;
  uint32_t n_ = 0;
  std::deque<std::pair<uint32_t, std::string>> ring_;
  std::string line_;
  bool discarding_ = false;

  std::vector<Buz> buz_;
  std::vector<Out> out_;
  RoundTimes rt_[2];
  Range range_;
  uint32_t sendNo_ = 0;
  std::deque<ArmStamp> armStamps_;
  bool pairOpen_ = false;
  uint64_t pairUntil_ = 0;
  uint64_t nextBeacon_ = 0, nextHb_ = 0, nextLostCheck_ = 0;
  long long chOkId_ = -1;
  uint32_t statusS_ = 10, lostS_ = 6;
  uint16_t fwUpdId_ = 0;
};

}  // namespace gsb
