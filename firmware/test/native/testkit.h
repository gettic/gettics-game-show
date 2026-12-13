// Mini test framework + simulated world (fake clock, fake lossy ESP-NOW air, fake Pi) for the PC tests.
// Builds with any C++17 compiler; no Arduino, no hardware.
#pragma once
#include <cstdio>
#include <cstring>
#include <memory>
#include <random>
#include <string>
#include <vector>

#include "gsb_buzzer.h"
#include "gsb_hub.h"
#include "gsb_json.h"

extern int g_fail, g_checks;
extern const char* g_test;

#define CHECK(c)                                                                  \
  do {                                                                            \
    g_checks++;                                                                   \
    if (!(c)) {                                                                   \
      g_fail++;                                                                   \
      printf("FAIL %s:%d [%s] %s\n", __FILE__, __LINE__, g_test, #c);             \
    }                                                                             \
  } while (0)
#define CHECK_EQ(a, b)                                                                                    \
  do {                                                                                                    \
    g_checks++;                                                                                           \
    long long va_ = (long long)(a), vb_ = (long long)(b);                                                 \
    if (va_ != vb_) {                                                                                     \
      g_fail++;                                                                                           \
      printf("FAIL %s:%d [%s] %s == %s (%lld vs %lld)\n", __FILE__, __LINE__, g_test, #a, #b, va_, vb_); \
    }                                                                                                     \
  } while (0)

namespace sim {

using namespace gsb;
struct World;

struct Node {
  uint8_t mac[6];
  uint8_t ch = 1;
  bool on = true;        // false = out of range / switched off
  double extraDrop = 0;  // extra loss for this node (receive and send)
};

struct HubIOT : HubIO {
  World* w = nullptr;
  size_t node = 0;
  std::vector<std::string> lines;
  struct ArmSend { uint16_t round, copy; uint64_t at; };
  std::vector<ArmSend> armSends;
  uint64_t txDelay = 0;   // time a frame waits in the radio's queue before it goes on the air
  uint32_t queued = 0;    // frames queued (send numbers handed out)
  struct Done { uint32_t no; uint64_t at; };
  std::vector<Done> dones;   // send-done reports still to come
  bool radioSend(const uint8_t* d, size_t n) override;
  void setChannel(uint8_t ch) override;
  void serialWrite(const std::string& l) override { lines.push_back(l); }
  uint32_t random32() override;
};

struct BuzIOT : BuzzerIO {
  World* w = nullptr;
  size_t node = 0;
  int saves = 0, sleeps = 0, fwStarts = 0;
  BuzzerStore saved;
  FwRequest fw;
  void radioSend(const uint8_t* dest, const uint8_t* d, size_t n) override;
  void setChannel(uint8_t ch) override;
  void save(const BuzzerStore& s) override { saves++; saved = s; }
  uint32_t random32() override;
  void requestSleep() override { sleeps++; }
  void startFirmwareUpdate(const FwRequest& r) override { fwStarts++; fw = r; }
};

struct Press { uint8_t btn; uint64_t start, len; };

struct Hub {
  size_t node;
  HubIOT io;
  std::unique_ptr<HubCore> core;
  size_t seenLines = 0;
  std::vector<JVal> evs;   // every event line the "Pi" received, parsed
  long long nextId = 1;
  void collect();
  long long cmd(World& w, std::string json);   // adds "id", returns it
  std::vector<JVal> get(const char* ev);
  int count(const char* ev) { return (int)get(ev).size(); }
};

struct Buz {
  size_t node;
  BuzIOT io;
  std::unique_ptr<BuzzerCore> core;
  std::vector<Press> presses;
  uint64_t lastSample = 0;
  bool silent = false;   // stop feeding buttons (sleeping etc.)
};

struct World {
  uint64_t now = 1000000;
  uint64_t step = 100;
  std::mt19937 rng{12345};
  double drop = 0, dup = 0;
  uint32_t minDelay = 50, maxDelay = 300;
  int hubRssiJitter = 0;   // > 0: the hub's RSSI readings vary from -50 down to -50 - jitter
  std::vector<Node> nodes;
  std::vector<std::unique_ptr<Hub>> hubs;
  std::vector<std::unique_ptr<Buz>> buz;
  struct Pkt { uint64_t at; size_t to; uint8_t src[6]; uint8_t ch; std::vector<uint8_t> d; };
  std::vector<Pkt> air;
  uint64_t framesSent = 0;

  uint32_t rnd() { return (uint32_t)rng(); }
  double frand() { return std::uniform_real_distribution<double>(0, 1)(rng); }

  Hub& addHub(uint8_t last, uint8_t ch = 1);
  Buz& addBuzzer(const BuzzerStore& st = BuzzerStore());
  void restartHub(Hub& h, uint8_t ch = 1);   // new HubCore (new boot), same board
  void send(size_t from, const uint8_t* dest, const uint8_t* d, size_t n, uint64_t queueDelay = 0);
  void tickOnce();
  void run(uint64_t us);
  void press(Buz& b, uint8_t btn, uint64_t at, uint64_t len = 80000) { b.presses.push_back({btn, at, len}); }
};

std::string macOf(const uint8_t m[6]);
// pairs every buzzer to hub h with bid = index + 1 (assign straight away; buzzers accept that while unpaired)
void pairAll(World& w, Hub& h);

}  // namespace sim
