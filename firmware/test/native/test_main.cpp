// PC unit tests for the shared firmware logic (hub radio + buzzer), with a fake clock and a fake lossy radio.
// Build and run: see test/run_native_tests.sh
#include <algorithm>
#include <map>
#include <set>

#include "gsb_debounce.h"
#include "gsb_frames.h"
#include "gsb_util.h"
#include "testkit.h"

using namespace gsb;
using namespace sim;

static const long long NUL_ = -999999;
static long long I(const JVal& e, const char* k) {
  const JVal* x = e.get(k);
  return (x && x->isNum()) ? x->i : NUL_;
}
static std::string S(const JVal& e, const char* k) {
  const JVal* x = e.get(k);
  return (x && x->isStr()) ? x->s : "";
}
static bool isNull(const JVal& e, const char* k) {
  const JVal* x = e.get(k);
  return x && x->k == JVal::NUL;
}
static std::vector<long long> L(const JVal& e, const char* k) {
  std::vector<long long> v;
  const JVal* x = e.get(k);
  if (x && x->k == JVal::ARR)
    for (auto& a : x->a) v.push_back(a.i);
  return v;
}
static JVal lastOf(Hub& h, const char* ev) {
  auto v = h.get(ev);
  return v.empty() ? JVal() : v.back();
}
static JVal deliveryFor(Hub& h, long long id) {
  for (auto& e : h.get("delivery"))
    if (I(e, "id") == id) return e;
  return JVal();
}
static uint64_t copy0(Hub& h, uint16_t round) {
  for (auto& a : h.io.armSends)
    if (a.round == round && a.copy == 0) return a.at;
  return 0;
}

// ------------------------------------------------------------------------------------------------- basics

static void testJson() {
  g_test = "json";
  JVal v;
  CHECK(jsonParse("{\"a\":1,\"b\":[1,2,{\"c\":\"x\\n\\u00e6\"}],\"d\":null,\"e\":true,\"f\":-2.5}", v));
  CHECK_EQ(I(v, "a"), 1);
  CHECK(v.get("b")->a.size() == 3);
  CHECK(v.get("b")->a[2].get("c")->s == "x\n\xc3\xa6");
  CHECK(isNull(v, "d"));
  CHECK(v.get("e")->b);
  CHECK(!v.get("f")->isInt);
  CHECK(!jsonParse("{\"a\":1} x", v));
  CHECK(!jsonParse("{\"a\":}", v));
  CHECK(!jsonParse("[[[[[[[[[[[1]]]]]]]]]]]", v));   // too deep
  CHECK(!jsonParse("ets Jun  8 2016 00:22:57", v));
  JObj o;
  o.str("s", "q\"\\\n").num("n", -5).null("z");
  CHECK(o.done() == "{\"s\":\"q\\\"\\\\\\n\",\"n\":-5,\"z\":null}");
}

static void testUtil() {
  g_test = "util";
  uint8_t m[6];
  CHECK(strToMac("24:6F:28:0A:bc:FF", m));
  CHECK(macToStr(m) == "24:6F:28:0A:BC:FF");
  CHECK(!strToMac("24:6F:28:0A:BC", m));
  uint8_t c[3];
  CHECK(parseColor("#FF8000", c) && c[0] == 255 && c[1] == 128 && c[2] == 0);
  CHECK(!parseColor("FF8000", c));
  uint8_t b[64];
  size_t n = 0;
  CHECK(base64Decode("aGVsbG8=", b, sizeof b, &n) && n == 5 && memcmp(b, "hello", 5) == 0);
  CHECK(ledOfButton(BTN_DOME) == LED_DOME && ledOfButton(BTN_A) == 2 && ledOfButton(BTN_D) == 5);
  CHECK(ledFromName("band") == 1 && ledFromName("dome") == 0 && ledFromName("C") == 4 && ledFromName("x") == -1);
  CHECK_EQ(batteryPercent(4200), 100);
  CHECK_EQ(batteryPercent(3300), 0);
  CHECK_EQ(batteryPercent(3820), 50);
  int prev = -1;
  bool mono = true;
  for (int mv = 3200; mv <= 4300; mv += 5) {
    int p = batteryPercent((uint16_t)mv);
    if (p < prev) mono = false;
    prev = p;
  }
  CHECK(mono);

  // RSSI only from ESP-NOW frames, per sender
  uint8_t f[60];
  memset(f, 0, sizeof f);
  f[0] = 0xD0;
  const uint8_t snd[6] = {0x24, 0x6F, 0x28, 1, 2, 3};
  memcpy(f + 10, snd, 6);
  f[24] = 0x7F; f[25] = 0x18; f[26] = 0xFE; f[27] = 0x34;
  f[32] = 0xDD; f[33] = 20; f[34] = 0x18; f[35] = 0xFE; f[36] = 0x34; f[37] = 0x04;
  uint8_t src[6];
  CHECK(espNowSender(f, sizeof f, src) && macEq(src, snd));
  CHECK(!espNowSender(f, 38, src));          // too short
  f[0] = 0x80;                                // a Wi-Fi beacon of some other network
  CHECK(!espNowSender(f, sizeof f, src));
  f[0] = 0xD0;
  f[37] = 0x05;                               // another vendor's action frame type
  CHECK(!espNowSender(f, sizeof f, src));
  RssiBySender rs;
  const uint8_t other[6] = {0x24, 0x6F, 0x28, 9, 9, 9};
  CHECK_EQ(rs.get(snd), 0);
  rs.put(snd, -61);
  rs.put(other, -40);
  CHECK_EQ(rs.get(snd), -61);
  CHECK_EQ(rs.get(other), -40);
  rs.put(snd, -70);
  CHECK_EQ(rs.get(snd), -70);
  for (uint8_t i = 0; i < 8; i++) {           // 8 newer senders push the oldest out
    uint8_t m2[6] = {1, 1, 1, 1, 1, i};
    rs.put(m2, -30);
  }
  CHECK_EQ(rs.get(snd), 0);
}

static void testFrames() {
  g_test = "frames";
  Writer w;
  Header h;
  h.type = FT_LED; h.seq = 513; h.bid = 7; h.round = 9; h.boot = 0xBEEF;
  w.header(h);
  Targets t;
  t.all = false; t.n = 2; t.bids[0] = 3; t.bids[1] = 300;
  w.targets(t);
  LedSet l[2];
  l[0].i = 1; l[0].rgb[0] = 255; l[0].fx = FX_BLINK; l[0].ms = 250;
  l[1].i = 4; l[1].fx = FX_AUTO;
  w.ledsets(l, 2);
  CHECK(!w.overflow);
  Reader r(w.buf, w.n);
  Header g;
  CHECK(r.header(g));
  CHECK(g.type == FT_LED && g.seq == 513 && g.bid == 7 && g.round == 9 && g.boot == 0xBEEF);
  Targets t2;
  r.targets(t2);
  CHECK(!t2.all && t2.n == 2 && t2.has(300) && !t2.has(4));
  LedSet l2[MAX_LEDSET];
  CHECK_EQ(r.ledsets(l2, MAX_LEDSET), 2);
  CHECK(l2[0].rgb[0] == 255 && l2[0].fx == FX_BLINK && l2[0].ms == 250 && l2[1].fx == FX_AUTO);
  CHECK(!r.bad() && r.left() == 0);
  w.buf[0] = 0x00;   // wrong magic
  Reader r2(w.buf, w.n);
  CHECK(!r2.header(g));
  Reader r3(w.buf, 5);   // too short
  CHECK(!r3.header(g));
  Writer big;
  for (int i = 0; i < 300; i++) big.u8(1);
  CHECK(big.overflow && big.n == FRAME_MAX);
}

static void testDebounce() {
  g_test = "debounce";
  Debouncer d;
  uint64_t t = 1000000, press = 1000050;
  int presses = 0, releases = 0;
  uint64_t got = 0;
  for (uint64_t now = t; now < t + 200000; now += 100) {
    bool down = now >= press && now < press + 100000;
    if (down && now - press < 3000 && ((now - press) / 500) % 2 == 1) down = false;   // bounce
    uint64_t edge = (press > now - 100 && press <= now) ? press : 0;
    auto e = d.update(now, down, edge);
    if (e == Debouncer::PRESS) { presses++; got = d.pressTime(); }
    if (e == Debouncer::RELEASE) releases++;
  }
  CHECK_EQ(presses, 1);
  CHECK_EQ(releases, 1);
  CHECK_EQ(got, press);   // time of first contact, not of the confirmation
  // a 5 ms glitch is not a press
  Debouncer g;
  int gp = 0;
  for (uint64_t now = t; now < t + 100000; now += 100) {
    bool down = now >= t + 1000 && now < t + 6000;
    if (g.update(now, down, 0) == Debouncer::PRESS) gp++;
  }
  CHECK_EQ(gp, 0);
  // held for 5 s: one press only
  Debouncer hd;
  int hp = 0;
  for (uint64_t now = t; now < t + 5000000; now += 1000)
    if (hd.update(now, now >= t + 1000, 0) == Debouncer::PRESS) hp++;
  CHECK_EQ(hp, 1);
  CHECK(hd.down());
}

// ------------------------------------------------------------------------------------------------- serial

static void testSerialBasics() {
  g_test = "serial";
  World w;
  Hub& h = w.addHub(1);
  auto hello = h.get("hello");
  CHECK_EQ(hello.size(), 1);
  CHECK(S(hello[0], "role") == "hub_radio");
  CHECK_EQ(I(hello[0], "proto"), 1);
  CHECK_EQ(I(hello[0], "max_line"), 512);
  CHECK_EQ(S(hello[0], "boot").size(), 8);
  CHECK(S(hello[0], "mac") == "30:AE:A4:00:00:01");
  w.run(3050000);
  CHECK_EQ(h.count("hb"), 3);
  // junk and errors
  std::string junk = "ets Jun  8 2016\n{\"cmd\":\"dance\",\"id\":9}\n{\"id\":4}\n";
  h.core->onSerialBytes(junk.data(), junk.size(), w.now);
  std::string longLine(600, 'x');
  longLine += "\n{\"cmd\":\"info\",\"id\":0}\r\n";
  h.core->onSerialBytes(longLine.data(), longLine.size(), w.now);
  auto errs = h.get("err");
  CHECK_EQ(errs.size(), 4);
  if (errs.size() == 4) {
    CHECK(S(errs[0], "code") == "bad_json");
    CHECK(S(errs[1], "code") == "unknown_cmd" && I(errs[1], "id") == 9);
    CHECK(S(errs[2], "code") == "bad_args" && I(errs[2], "id") == 4);
    CHECK(S(errs[3], "code") == "line_too_long");
  }
  CHECK_EQ(h.count("hello"), 2);   // info (id 0, as the Pi sends it) works after the long line
  long long id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":0}");
  CHECK(S(lastOf(h, "err"), "code") == "bad_args" && I(lastOf(h, "err"), "id") == id);
  h.cmd(w, "{\"cmd\":\"config\"}");   // the Pi sends config without arguments after a new boot
  CHECK_EQ(I(lastOf(h, "ok"), "id"), h.nextId - 1);
}

// ------------------------------------------------------------------------------------------------- pairing

static void testPairing() {
  g_test = "pairing";
  World w;
  Hub& h = w.addHub(1);
  Buz& b = w.addBuzzer();
  w.run(100000);
  h.cmd(w, "{\"cmd\":\"pair_mode\",\"on\":true,\"s\":60}");
  w.press(b, BTN_DOME, w.now + 10000);
  w.run(200000);
  auto pr = h.get("pair_req");
  CHECK_EQ(pr.size(), 1);
  CHECK_EQ(h.count("press"), 0);   // an unpaired buzzer's press is a pairing request, not a press
  if (pr.empty()) return;
  CHECK(S(pr[0], "mac") == "24:6F:28:00:00:01");
  CHECK_EQ(I(pr[0], "bid"), 0);
  CHECK_EQ(pr[0].get("btns")->a.size(), 5);
  CHECK(pr[0].get("btns")->a[0].s == "dome" && pr[0].get("btns")->a[4].s == "D");
  CHECK_EQ(I(pr[0], "leds"), 6);
  long long id = h.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":4,\"color\":\"#00FF00\"}");
  w.run(200000);
  auto as = h.get("assigned");
  CHECK_EQ(as.size(), 1);
  if (!as.empty()) CHECK_EQ(I(as[0], "bid"), 4);
  CHECK(b.core->store().paired && b.core->store().bid == 4 && b.core->store().color[1] == 255);
  CHECK_EQ(b.io.saves, 1);
  auto d = deliveryFor(h, id);
  CHECK(L(d, "acked") == std::vector<long long>{4});
  // status reaches the Pi
  w.run(2500000);
  auto st = h.get("status");
  CHECK(!st.empty());
  if (!st.empty()) {
    CHECK_EQ(I(st[0], "bid"), 4);
    CHECK_EQ(I(st[0], "bat_mv"), 4000);
    CHECK_EQ(I(st[0], "bat_pct"), 82);
  }
  // Question 2: the same assign again only changes the color (no re-pairing, no lost round)
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":3,\"mode\":\"buzz\"}");
  w.run(100000);
  CHECK_EQ(b.core->armedRound(), 3);
  h.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":4,\"color\":\"#0000FF\"}");
  w.run(200000);
  CHECK_EQ(b.core->armedRound(), 3);
  CHECK(b.core->store().color[2] == 255 && b.core->store().color[1] == 0);
  CHECK_EQ(b.io.saves, 2);
  h.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":4,\"color\":\"#0000FF\"}");
  w.run(200000);
  CHECK_EQ(b.io.saves, 2);   // nothing changed: flash not written
  // list
  h.cmd(w, "{\"cmd\":\"list\"}");
  auto li = h.get("buzzer");
  CHECK_EQ(li.size(), 1);
  // unassign
  h.cmd(w, "{\"cmd\":\"unassign\",\"mac\":\"24:6F:28:00:00:01\"}");
  w.run(200000);
  CHECK(!b.core->store().paired && b.core->store().bid == 0);
}

// ------------------------------------------------------------------------------------------------- rounds

static void testRoundLossless() {
  g_test = "round";
  World w;
  Hub& h = w.addHub(1);
  for (int i = 0; i < 3; i++) w.addBuzzer();
  pairAll(w, h);
  long long id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":7,\"mode\":\"buzz\",\"feedback\":\"flash\",\"to\":\"all\"}");
  w.run(50000);
  auto d = deliveryFor(h, id);
  CHECK(L(d, "acked") == (std::vector<long long>{1, 2, 3}));
  CHECK(L(d, "missing").empty());
  uint64_t t0 = copy0(h, 7);
  CHECK(t0 != 0);
  uint64_t p2 = t0 + 123456, p3 = t0 + 98765;
  w.press(*w.buz[1], BTN_DOME, p2);
  w.press(*w.buz[2], BTN_DOME, p3);
  w.run(300000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 2);
  for (auto& e : pr) {
    long long truth = I(e, "bid") == 2 ? 123456 : 98765;
    CHECK(llabs(I(e, "t_us") - truth) <= 400);
    CHECK_EQ(I(e, "round"), 7);
    CHECK_EQ(I(e, "press_no"), 1);
    CHECK(S(e, "btn") == "dome");
  }
  // after lock, presses are round 0 with no time
  h.cmd(w, "{\"cmd\":\"lock\",\"round\":7}");
  w.run(50000);
  w.press(*w.buz[0], BTN_DOME, w.now + 1000);
  w.run(200000);
  auto last = lastOf(h, "press");
  CHECK_EQ(I(last, "round"), 0);
  CHECK(isNull(last, "t_us"));
  CHECK_EQ(I(last, "press_no"), 1);
  w.press(*w.buz[0], BTN_A, w.now + 1000);
  w.run(200000);
  CHECK_EQ(I(lastOf(h, "press"), "press_no"), 2);   // round-0 numbers count up per radio boot
  CHECK(S(lastOf(h, "press"), "btn") == "A");
}

static void testLossyFairness() {
  g_test = "lossy";
  World w;
  w.drop = 0.30;
  w.dup = 0.15;
  w.maxDelay = 3000;   // up to 3 ms late, so frames also arrive out of order
  Hub& h = w.addHub(1);
  const int N = 10;
  for (int i = 0; i < N; i++) w.addBuzzer();
  pairAll(w, h);
  w.run(1000000);
  CHECK_EQ(h.count("assigned"), N);
  int rounds = 0, totalPresses = 0;
  for (int round = 20; round < 30; round++) {
    size_t before = h.get("press").size();
    h.cmd(w, "{\"cmd\":\"arm\",\"round\":" + std::to_string(round) + ",\"mode\":\"choice\"}");
    w.run(5000);
    uint64_t t0 = copy0(h, (uint16_t)round);
    // every buzzer presses 1-3 times, presses 8 ms apart in a shuffled order
    std::vector<int> order;
    for (int i = 0; i < N; i++) order.push_back(i);
    std::shuffle(order.begin(), order.end(), w.rng);
    std::map<std::pair<long long, long long>, long long> truth;   // (bid, press_no) -> true time since t0
    uint64_t at = t0 + 300000;
    std::map<int, int> count;
    for (int k = 0; k < N * 2; k++) {
      int i = order[k % N];
      if (count[i] >= 1 + i % 3) continue;
      count[i]++;
      w.press(*w.buz[i], (uint8_t)(1 + (k % 4)), at, 60000);
      truth[{i + 1, count[i]}] = (long long)(at - t0);
      at += 8000 + (k % 2) * 70000;   // also give the button time to be released
    }
    w.run(at - w.now + 3000000);
    auto all = h.get("press");
    std::set<std::pair<long long, long long>> seen;
    std::vector<std::pair<long long, long long>> byTime;   // (t_us, truth)
    bool ok = true;
    for (size_t k = before; k < all.size(); k++) {
      auto& e = all[k];
      if (I(e, "round") != round) { ok = false; continue; }
      auto key = std::make_pair(I(e, "bid"), I(e, "press_no"));
      if (seen.count(key)) { ok = false; printf("  double press bid %lld no %lld\n", key.first, key.second); }
      seen.insert(key);
      auto tr = truth.find(key);
      if (tr == truth.end()) { ok = false; continue; }
      if (isNull(e, "t_us") || llabs(I(e, "t_us") - tr->second) > 3200) {
        ok = false;
        printf("  bad time bid %lld: %lld vs %lld\n", key.first, I(e, "t_us"), tr->second);
      }
      byTime.push_back({I(e, "t_us"), tr->second});
    }
    CHECK(ok);
    CHECK_EQ(seen.size(), truth.size());   // nothing lost, nothing twice
    std::sort(byTime.begin(), byTime.end());
    bool ordered = true;
    for (size_t k = 1; k < byTime.size(); k++)
      if (byTime[k].second < byTime[k - 1].second) ordered = false;
    CHECK(ordered);   // order by t_us = true order of the presses
    totalPresses += (int)truth.size();
    rounds++;
  }
  CHECK_EQ(rounds, 10);
  printf("  lossy: %d presses over 10 rounds with 30%% loss, 15%% duplicates, 0-3 ms jitter\n", totalPresses);
}

static void testArmSubset() {
  g_test = "arm_subset";
  World w;
  Hub& h = w.addHub(1);
  for (int i = 0; i < 3; i++) w.addBuzzer();
  pairAll(w, h);
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":5,\"mode\":\"buzz\"}");
  w.run(50000);
  CHECK_EQ(w.buz[1]->core->armedRound(), 5);
  // Question 3: arm with a list - the others are left unarmed (round 0)
  long long id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":6,\"mode\":\"buzz\",\"to\":[1,3]}");
  w.run(50000);
  CHECK(L(deliveryFor(h, id), "acked") == (std::vector<long long>{1, 3}));
  CHECK_EQ(w.buz[0]->core->armedRound(), 6);
  CHECK_EQ(w.buz[1]->core->armedRound(), 0);
  CHECK_EQ(w.buz[2]->core->armedRound(), 6);
  w.press(*w.buz[1], BTN_DOME, w.now + 1000);
  w.press(*w.buz[2], BTN_DOME, w.now + 2000);
  w.run(200000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 2);
  for (auto& e : pr) {
    if (I(e, "bid") == 2) { CHECK_EQ(I(e, "round"), 0); CHECK(isNull(e, "t_us")); }
    if (I(e, "bid") == 3) { CHECK_EQ(I(e, "round"), 6); CHECK(!isNull(e, "t_us")); }
  }
  // empty list: nobody armed, delivery straight away
  id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":8,\"to\":[]}");
  w.run(50000);
  CHECK(!deliveryFor(h, id).o.empty());
  CHECK_EQ(w.buz[0]->core->armedRound(), 0);
}

static void testMissingAndLost() {
  g_test = "missing_lost";
  World w;
  Hub& h = w.addHub(1);
  for (int i = 0; i < 2; i++) w.addBuzzer();
  pairAll(w, h);
  w.run(3000000);
  w.nodes[w.buz[1]->node].on = false;
  long long id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":2,\"mode\":\"buzz\"}");
  w.run(1100000);
  auto d = deliveryFor(h, id);
  CHECK(L(d, "acked") == std::vector<long long>{1});
  CHECK(L(d, "missing") == std::vector<long long>{2});
  w.run(6000000);
  auto lost = h.get("buzzer_lost");
  CHECK_EQ(lost.size(), 1);
  if (!lost.empty()) CHECK_EQ(I(lost[0], "bid"), 2);
  CHECK_EQ(h.count("buzzer_back"), 0);
  // the buzzer comes back in range: it gets the arm through the background resends, and "back" is reported
  w.nodes[w.buz[1]->node].on = true;
  w.run(10000000);   // it was scanning channels while alone: up to 13 x 600 ms to find the hub again
  CHECK_EQ(h.count("buzzer_back"), 1);
  CHECK_EQ(w.buz[1]->core->armedRound(), 2);
}

static void testSyncReplay() {
  g_test = "sync";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  pairAll(w, h);
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":1}");
  w.run(50000);
  for (int k = 0; k < 3; k++) w.press(*w.buz[0], BTN_DOME, w.now + 1000 + k * 200000);
  w.run(800000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 3);
  if (pr.size() != 3) return;
  long long n1 = I(pr[0], "n");
  std::string boot = S(h.get("hello")[0], "boot");
  size_t before = h.get("press").size();
  h.cmd(w, "{\"cmd\":\"sync\",\"after\":" + std::to_string(n1) + ",\"boot\":\"" + boot + "\"}");
  auto after = h.get("press");
  CHECK_EQ(after.size() - before, 2);   // the 2 presses after n1 again
  before = after.size();
  h.cmd(w, "{\"cmd\":\"sync\",\"after\":" + std::to_string(n1) + ",\"boot\":\"00000000\"}");
  CHECK_EQ(h.get("press").size() - before, 3);   // other boot: everything since the start
  // hb carries the last event number, not a new one
  w.run(1100000);
  CHECK_EQ(I(lastOf(h, "hb"), "n"), (long long)h.core->lastEventNo());
}

static void testRadioRestart() {
  g_test = "radio_restart";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  pairAll(w, h);
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":11}");
  w.run(50000);
  // the hub radio stops hearing (unplugged); a press happens and is resent until confirmed
  w.nodes[h.node].on = false;
  w.press(*w.buz[0], BTN_DOME, w.now + 1000);
  w.run(500000);
  CHECK_EQ(h.count("press"), 0);
  CHECK(w.buz[0]->core->pendingCount() >= 1);
  w.restartHub(h);
  w.nodes[h.node].on = true;
  w.run(500000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 1);
  if (!pr.empty()) {
    CHECK_EQ(I(pr[0], "round"), 11);
    CHECK(isNull(pr[0], "t_us"));   // the new radio boot has no time base for round 11
  }
  CHECK_EQ(w.buz[0]->core->pendingCount(), 0);
}

static void testHubOutOfRangeKeepsTime() {
  g_test = "hub_gap";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  w.addBuzzer();
  pairAll(w, h);
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":12,\"mode\":\"choice\"}");
  w.run(50000);
  uint64_t t0 = copy0(h, 12);
  w.nodes[h.node].on = false;   // 2 s of nothing (interference)
  w.press(*w.buz[1], BTN_C, t0 + 400000);
  w.press(*w.buz[0], BTN_A, t0 + 900000);
  w.press(*w.buz[1], BTN_D, t0 + 1300000);   // answer changed
  w.run(2000000);
  CHECK_EQ(h.count("press"), 0);
  w.nodes[h.node].on = true;
  w.run(500000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 3);
  for (auto& e : pr) {
    long long truth = I(e, "bid") == 1 ? 900000 : I(e, "press_no") == 1 ? 400000 : 1300000;
    CHECK(llabs(I(e, "t_us") - truth) <= 400);   // late arrival, same fair time
  }
  // press_no lets the Pi apply "locked" (lowest) or "changeable" (highest)
  for (auto& e : pr)
    if (I(e, "bid") == 2) CHECK(S(e, "btn") == (I(e, "press_no") == 1 ? "C" : "D"));
}

static void testChannel() {
  g_test = "channel";
  World w;
  Hub& h = w.addHub(1);
  for (int i = 0; i < 3; i++) w.addBuzzer();
  pairAll(w, h);
  w.nodes[w.buz[2]->node].on = false;   // this one misses the change
  long long id = h.cmd(w, "{\"cmd\":\"set_channel\",\"ch\":6}");
  CHECK_EQ(h.count("ok"), 3);   // 3 assigns so far; ok for the change comes after the switch
  w.run(400000);
  CHECK_EQ(I(lastOf(h, "ok"), "id"), id);
  CHECK_EQ(h.core->channel(), 6);
  CHECK_EQ(w.buz[0]->core->channel(), 6);
  CHECK_EQ(w.buz[0]->core->store().ch, 6);
  w.nodes[w.buz[2]->node].on = true;
  w.run(15000000);   // scans 1..13 (600 ms each) and finds the hub on 6
  CHECK_EQ(w.buz[2]->core->channel(), 6);
  CHECK(!w.buz[2]->core->scanning());
  CHECK_EQ(w.buz[2]->core->store().ch, 6);
  long long a = h.cmd(w, "{\"cmd\":\"arm\",\"round\":4}");
  w.run(100000);
  CHECK(L(deliveryFor(h, a), "acked") == (std::vector<long long>{1, 2, 3}));
}

static void testLeds() {
  g_test = "leds";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  w.addBuzzer();
  pairAll(w, h);
  w.run(2500000);   // battery colour at power-on is over
  Buz& b = *w.buz[0];
  uint8_t px[LED_COUNT][3];
  b.core->render(w.now, px);
  CHECK(px[LED_DOME][0] == 64 && px[LED_DOME][1] == 0);   // player color #FF0000 at the 64/255 cap
  CHECK(px[LED_BAND][0] == 64 && px[LED_BAND][1] == 0);   // band on auto = same as the main button
  CHECK(px[LED_A][0] == 0 && px[LED_A][1] == 0 && px[LED_A][2] == 0);
  // answer colors by name (numbers 2-5 work too)
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":2,\"mode\":\"choice\",\"feedback\":\"hold\",\"leds\":["
           "{\"i\":\"A\",\"c\":\"#FF8000\"},{\"i\":\"B\",\"c\":\"#00C8FF\"},{\"i\":4,\"c\":\"#FF40A0\"},{\"i\":\"D\",\"c\":\"#20E040\"}]}");
  w.run(50000);
  b.core->render(w.now, px);
  CHECK(px[LED_A][0] == 64 && px[LED_A][1] == 32 && px[LED_A][2] == 0);   // orange, scaled
  CHECK(px[LED_B][1] == 50 && px[LED_B][2] == 64);                       // cyan, scaled
  CHECK(px[LED_C][0] == 64 && px[LED_C][1] == 16);                       // pink
  CHECK(px[LED_BAND][0] == 64);                                          // band: still the player color
  w.press(b, BTN_B, w.now + 1000);
  w.run(100000);
  b.core->render(w.now, px);
  CHECK(px[LED_B][2] == 64);   // the pick stays bright
  CHECK(px[LED_A][0] == 16);   // the other answer buttons are dimmed to a quarter
  CHECK(px[LED_BAND][0] == 64 && px[LED_DOME][0] == 64);   // band and main button are not dimmed
  // reveal: correct C, buzzer 1 picked B (wrong), buzzer 2 picked C (right)
  h.cmd(w, "{\"cmd\":\"reveal\",\"round\":2,\"right\":\"#00FF00\",\"wrong\":\"#FF0000\",\"correct\":\"C\","
           "\"picks\":{\"1\":\"B\",\"2\":\"C\"}}");
  w.run(50000);
  b.core->render(w.now, px);
  CHECK(px[LED_C][1] == 64 && px[LED_C][0] == 0);         // correct = green
  CHECK(px[LED_B][0] == 64 && px[LED_B][1] == 0);         // picked wrong = red
  CHECK(px[LED_DOME][0] == 64 && px[LED_DOME][1] == 0);   // main button red
  CHECK(px[LED_BAND][0] == 64 && px[LED_BAND][1] == 0);   // band red too
  CHECK(px[LED_A][0] == 0 && px[LED_D][1] == 0);          // others off
  uint8_t p2[LED_COUNT][3];
  w.buz[1]->core->render(w.now, p2);
  CHECK(p2[LED_DOME][1] == 64 && p2[LED_BAND][1] == 64 && p2[LED_C][1] == 64 && p2[LED_B][2] == 0);   // right
  // the winner light the Pi sends now (led i:0 blink): the band flashes with it
  h.cmd(w, "{\"cmd\":\"led\",\"to\":[1],\"leds\":[{\"i\":0,\"c\":\"#FFFFFF\",\"fx\":\"blink\",\"ms\":250}]}");
  w.run(50000);
  bool sawOn = false, sawOff = false, bandSame = true;
  for (int k = 0; k < 10; k++) {
    w.run(30000);
    b.core->render(w.now, px);
    if (px[LED_DOME][2] == 64) sawOn = true;
    if (px[LED_DOME][2] == 0) sawOff = true;
    if (memcmp(px[LED_DOME], px[LED_BAND], 3) != 0) bandSame = false;
  }
  CHECK(sawOn && sawOff && bandSame);
  // the band can be set on its own, and "auto" gives it back to the main button
  h.cmd(w, "{\"cmd\":\"led\",\"leds\":[{\"i\":\"band\",\"c\":\"#0000FF\"}]}");
  w.run(50000);
  b.core->render(w.now, px);
  CHECK(px[LED_BAND][2] == 64 && px[LED_BAND][0] == 0);
  h.cmd(w, "{\"cmd\":\"led\",\"leds\":[{\"i\":\"dome\",\"fx\":\"auto\"},{\"i\":\"band\",\"fx\":\"auto\"},"
           "{\"i\":\"B\",\"fx\":\"auto\"},{\"i\":\"C\",\"fx\":\"off\"}]}");
  w.run(50000);
  b.core->render(w.now, px);
  CHECK(px[LED_DOME][0] == 64 && px[LED_DOME][2] == 0);   // back to the player color
  CHECK(px[LED_BAND][0] == 64 && px[LED_BAND][2] == 0);
  CHECK(px[LED_B][0] == 0 && px[LED_C][1] == 0);
  long long bad = h.cmd(w, "{\"cmd\":\"led\",\"leds\":[{\"i\":\"E\",\"c\":\"#FFFFFF\"}]}");
  CHECK(I(lastOf(h, "err"), "id") == bad);   // unknown light name
  // brightness cap from config
  h.cmd(w, "{\"cmd\":\"config\",\"bright_max\":128}");
  w.run(50000);
  b.core->render(w.now, px);
  CHECK(px[LED_DOME][0] == 128);
  // identify blinks white
  h.cmd(w, "{\"cmd\":\"identify\",\"to\":[1]}");
  w.run(20000);
  bool white = false;
  for (int k = 0; k < 10; k++) {
    w.run(30000);
    b.core->render(w.now, px);
    if (px[LED_A][0] == 128 && px[LED_A][1] == 128 && px[LED_A][2] == 128) white = true;
  }
  CHECK(white);
}

static void testSleepAndBattery() {
  g_test = "sleep_battery";
  {
    World w;
    Hub& h = w.addHub(1);
    w.addBuzzer();
    w.addBuzzer();
    pairAll(w, h);
    w.buz[0]->core->battery(3200, w.now);
    for (int k = 0; k < 20; k++) w.buz[0]->core->battery(3200, w.now);   // the reading is averaged
    w.run(3500000);
    CHECK_EQ(w.buz[0]->io.sleeps, 1);
    CHECK_EQ(w.buz[1]->io.sleeps, 0);
    h.cmd(w, "{\"cmd\":\"sleep\",\"to\":[2]}");
    w.run(500000);
    CHECK_EQ(w.buz[1]->io.sleeps, 1);
  }
  {
    World w;
    w.step = 1000;
    Hub& h = w.addHub(1);
    w.addBuzzer();
    pairAll(w, h);
    w.nodes[h.node].on = false;   // hub gone
    w.run(9ULL * 60 * 1000000);
    CHECK_EQ(w.buz[0]->io.sleeps, 0);
    w.run(2ULL * 60 * 1000000);
    CHECK_EQ(w.buz[0]->io.sleeps, 1);   // 10 minutes without the hub
  }
  {
    World w;
    w.step = 1000;
    w.addBuzzer();   // never paired
    w.run(6ULL * 60 * 1000000);
    CHECK_EQ(w.buz[0]->io.sleeps, 1);
  }
}

static void testTwoHubs() {
  g_test = "two_hubs";
  World w;
  Hub& a = w.addHub(1);
  Hub& b = w.addHub(2);
  w.addBuzzer();
  w.addBuzzer();
  // buzzer 1 -> hub A, buzzer 2 -> hub B
  a.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":1}");
  w.run(100000);
  b.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:02\",\"bid\":1}");
  w.run(100000);
  CHECK(w.buz[0]->core->store().paired && w.buz[1]->core->store().paired);
  // hub B can't take over buzzer 1 (it is paired to A)
  b.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":9}");
  w.run(100000);
  CHECK_EQ(w.buz[0]->core->store().bid, 1);
  b.cmd(w, "{\"cmd\":\"arm\",\"round\":3}");
  w.run(100000);
  CHECK_EQ(w.buz[0]->core->armedRound(), 0);
  CHECK_EQ(w.buz[1]->core->armedRound(), 3);
  w.press(*w.buz[0], BTN_DOME, w.now + 1000);
  w.run(200000);
  CHECK_EQ(a.count("press"), 1);
  CHECK_EQ(b.count("press"), 0);
  // re-pairing to hub B: hub B opens pairing, dome held 3 s
  b.cmd(w, "{\"cmd\":\"pair_mode\",\"on\":true}");
  w.run(600000);
  w.press(*w.buz[0], BTN_DOME, w.now + 1000, 3500000);
  w.run(4000000);
  auto pr = b.get("pair_req");
  CHECK_EQ(pr.size(), 1);
  b.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"24:6F:28:00:00:01\",\"bid\":2}");
  w.run(200000);
  CHECK_EQ(w.buz[0]->core->store().bid, 2);
  CHECK(macEq(w.buz[0]->core->store().hub, w.nodes[b.node].mac));
}

static void testRangeTest() {
  g_test = "range";
  World w;
  w.drop = 0.2;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  pairAll(w, h);
  h.cmd(w, "{\"cmd\":\"range_test\",\"bid\":1,\"s\":3}");
  w.run(3500000);
  auto r = h.get("range");
  CHECK_EQ(r.size(), 3);
  for (auto& e : r) CHECK(I(e, "loss_pct") > 15 && I(e, "loss_pct") < 60);   // ping and pong both 20 % loss
  for (auto& e : r) {
    CHECK_EQ(I(e, "rssi_min"), -50);
    CHECK_EQ(I(e, "rssi_avg"), -50);
  }

  // readings that vary: min is the lowest, the average sits between min and the best value
  World w2;
  w2.hubRssiJitter = 10;
  Hub& h2 = w2.addHub(1);
  w2.addBuzzer();
  pairAll(w2, h2);
  h2.cmd(w2, "{\"cmd\":\"range_test\",\"bid\":1,\"s\":2}");
  w2.run(2500000);
  auto r2 = h2.get("range");
  CHECK_EQ(r2.size(), 2);
  for (auto& e : r2) {
    long long mn = I(e, "rssi_min"), avg = I(e, "rssi_avg");
    CHECK(mn >= -60 && mn <= -50);
    CHECK(avg >= mn && avg <= -50);
    CHECK(mn < avg);   // about 20 pongs a second: the lowest is below the average
  }

  // buzzer out of reach: no answers this second, so no min/average (null)
  World w3;
  Hub& h3 = w3.addHub(1);
  w3.addBuzzer();
  pairAll(w3, h3);
  w3.nodes[w3.buz[0]->node].on = false;
  h3.cmd(w3, "{\"cmd\":\"range_test\",\"bid\":1,\"s\":1}");
  w3.run(1500000);
  auto r3 = h3.get("range");
  CHECK_EQ(r3.size(), 1);
  if (!r3.empty()) {
    CHECK_EQ(I(r3[0], "loss_pct"), 100);
    CHECK(isNull(r3[0], "rssi_min") && isNull(r3[0], "rssi_avg"));
  }
}

// ARM copy times come from the radio's send-done, not from the send call: a copy that waited in the radio queue
// must not make one buzzer's press time differ from another's (PROTOCOL.md A5).
static void testArmSendDone() {
  g_test = "arm_send_done";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  w.addBuzzer();
  pairAll(w, h);
  // copy 0 waits 5 ms in the queue, and buzzer 2 misses it (it only gets copy 1, which goes out at once)
  h.io.txDelay = 5000;
  w.nodes[w.buz[1]->node].extraDrop = 1.0;
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":3,\"mode\":\"buzz\",\"to\":\"all\"}");
  h.io.txDelay = 0;
  w.nodes[w.buz[1]->node].extraDrop = 0;
  w.run(60000);
  uint64_t t0 = copy0(h, 3);   // when copy 0 really went on the air
  CHECK(t0 != 0);
  uint64_t p = t0 + 200000;    // both press at the same moment
  w.press(*w.buz[0], BTN_DOME, p);
  w.press(*w.buz[1], BTN_DOME, p);
  w.run(300000);
  auto pr = h.get("press");
  CHECK_EQ(pr.size(), 2);
  if (pr.size() == 2) {
    CHECK(llabs(I(pr[0], "t_us") - I(pr[1], "t_us")) <= 600);   // before the fix: about 5000 apart
    for (auto& e : pr) CHECK(llabs(I(e, "t_us") - 200000) <= 400);
  }

  // counting slipped (send-done far too late): the radio keeps the call time, times stay usable
  h.io.txDelay = 80000;
  h.cmd(w, "{\"cmd\":\"arm\",\"round\":4,\"mode\":\"buzz\",\"to\":\"all\"}");
  h.io.txDelay = 0;
  w.run(200000);
  uint64_t q = w.now + 50000;
  w.press(*w.buz[0], BTN_DOME, q);
  w.run(300000);
  auto last = lastOf(h, "press");
  CHECK_EQ(I(last, "round"), 4);
  CHECK(!isNull(last, "t_us"));
  // unknown send numbers are ignored
  h.core->onSendDone(999999, w.now);
  h.core->onSendDone(0, w.now);
}

// clearly fake test values, never a real key or signature
static const char* FAKE_SHA = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";
static const char* FAKE_SIG_B64 =
    "VEVTVC1PTkxZLUZBS0UtU0lHTkFUVVJFLVRFU1QtT05MWS1GQUtFLVNJR05BVFVSRS1URVNULU9OTFktRkFLRQ==";

static void testFirmwareUpdate() {
  g_test = "fw_update";
  World w;
  Hub& h = w.addHub(1);
  w.addBuzzer();
  w.addBuzzer();
  pairAll(w, h);
  w.buz[1]->core->battery(3600, w.now);
  for (int k = 0; k < 8; k++) w.buz[1]->core->battery(3600, w.now);   // ~10 %: too low for an update
  std::string cmd = std::string("{\"cmd\":\"fw_update\",\"to\":[1,2],\"fw\":\"0.2.0\",") +
                    "\"url\":\"http://192.168.4.1/fw/buzzer-0.2.0.bin\",\"size\":912384,\"sha256\":\"" + FAKE_SHA +
                    "\",\"sig\":\"" + FAKE_SIG_B64 + "\",\"ssid\":\"test-update-net\",\"pass\":\"test-one-time\"}";
  long long id = h.cmd(w, cmd);
  CHECK(S(lastOf(h, "ok"), "ev") == "ok" && I(lastOf(h, "ok"), "id") == id);
  w.run(3000000);
  CHECK(L(deliveryFor(h, id), "acked") == (std::vector<long long>{1, 2}));
  Buz& b = *w.buz[0];
  CHECK_EQ(b.io.fwStarts, 1);
  CHECK(b.io.fw.fw == "0.2.0" && b.io.fw.size == 912384 && b.io.fw.ssid == "test-update-net");
  CHECK(b.io.fw.url == "http://192.168.4.1/fw/buzzer-0.2.0.bin" && b.io.fw.pass == "test-one-time");
  CHECK(b.io.fw.sha256[0] == 0x00 && b.io.fw.sha256[31] == 0xff);
  CHECK(memcmp(b.io.fw.sig, "TEST-ONLY-FAKE-SIGNATURE", 24) == 0);
  CHECK_EQ(w.buz[1]->io.fwStarts, 0);
  auto fw = h.get("fw");
  bool acc = false, low = false;
  for (auto& e : fw) {
    if (I(e, "bid") == 1 && S(e, "state") == "accepted") acc = true;
    if (I(e, "bid") == 2 && S(e, "state") == "failed" && S(e, "err") == "low_battery") low = true;
  }
  CHECK(acc && low);
  // the download fails (e.g. no Wi-Fi): back on the radio with an error
  b.core->fwFailed(FWE_WIFI, w.now);
  w.run(300000);
  CHECK(S(lastOf(h, "fw"), "state") == "failed" && S(lastOf(h, "fw"), "err") == "wifi");
  // bad arguments
  h.cmd(w, "{\"cmd\":\"fw_update\",\"fw\":\"1\",\"url\":\"http://x/y.bin\",\"size\":1,\"sha256\":\"00\",\"sig\":\"\",\"ssid\":\"s\"}");
  CHECK(S(lastOf(h, "err"), "code") == "bad_args");
}

static void testFwDoneAfterRestart() {
  g_test = "fw_done";
  World w;
  Hub& h = w.addHub(1);
  BuzzerStore st;
  st.paired = 1;
  memcpy(st.hub, w.nodes[h.node].mac, 6);
  st.bid = 5;
  Buz& b = w.addBuzzer(st);
  b.core->fwUpdatedTo("test-buz");
  w.run(1500000);
  auto fw = h.get("fw");
  CHECK_EQ(fw.size(), 1);
  if (!fw.empty()) {
    CHECK(S(fw[0], "state") == "done");
    CHECK_EQ(I(fw[0], "bid"), 5);
    CHECK_EQ(I(fw[0], "pct"), 100);
  }
}

static void testDeliveryLineLimit() {
  g_test = "line_limit";
  World w;
  Hub& h = w.addHub(1);
  for (int i = 0; i < 60; i++) w.addBuzzer();
  pairAll(w, h);
  w.run(500000);
  long long id = h.cmd(w, "{\"cmd\":\"arm\",\"round\":9}");
  w.run(300000);
  auto d = deliveryFor(h, id);
  CHECK(!d.o.empty());
  CHECK_EQ((long long)L(d, "acked").size() + (I(d, "acked_more") == NUL_ ? 0 : I(d, "acked_more")), 60);
  // testkit.collect() already fails the run if any line is over 512 bytes
}

int main() {
  testJson();
  testUtil();
  testFrames();
  testDebounce();
  testSerialBasics();
  testPairing();
  testRoundLossless();
  testLossyFairness();
  testArmSubset();
  testMissingAndLost();
  testSyncReplay();
  testRadioRestart();
  testHubOutOfRangeKeepsTime();
  testChannel();
  testLeds();
  testSleepAndBattery();
  testTwoHubs();
  testRangeTest();
  testArmSendDone();
  testFirmwareUpdate();
  testFwDoneAfterRestart();
  testDeliveryLineLimit();
  printf("%d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
