#include "testkit.h"

#include <algorithm>

int g_fail = 0, g_checks = 0;
const char* g_test = "";

namespace sim {

std::string macOf(const uint8_t m[6]) { return gsb::macToStr(m); }

bool HubIOT::radioSend(const uint8_t* d, size_t n) {
  gsb::Reader r(d, n);
  gsb::Header h;
  if (r.header(h) && h.type == gsb::FT_ARM) {
    gsb::Targets t;
    r.targets(t);
    uint16_t copy = r.u16();
    armSends.push_back({h.round, copy, w->now + txDelay});   // the moment it really goes on the air
  }
  w->send(node, nullptr, d, n, txDelay);
  dones.push_back({++queued, w->now + txDelay});
  return true;
}
void HubIOT::setChannel(uint8_t ch) { w->nodes[node].ch = ch; }
uint32_t HubIOT::random32() { return w->rnd(); }

void BuzIOT::radioSend(const uint8_t* dest, const uint8_t* d, size_t n) { w->send(node, dest, d, n); }
void BuzIOT::setChannel(uint8_t ch) { w->nodes[node].ch = ch; }
uint32_t BuzIOT::random32() { return w->rnd(); }

void Hub::collect() {
  for (; seenLines < io.lines.size(); seenLines++) {
    std::string l = io.lines[seenLines];
    if (!l.empty() && l.back() == '\n') l.pop_back();
    JVal v;
    if (l.size() + 1 > 512) {
      printf("FAIL line longer than 512: %s\n", l.c_str());
      g_fail++;
    }
    if (jsonParse(l, v)) evs.push_back(v);
    else {
      printf("FAIL bad JSON from radio: %s\n", l.c_str());
      g_fail++;
    }
  }
}

long long Hub::cmd(World& w, std::string json) {
  long long id = nextId++;
  // add the id as first member
  json = "{\"id\":" + std::to_string(id) + "," + json.substr(1) + "\n";
  core->onSerialBytes(json.data(), json.size(), w.now);
  collect();
  return id;
}

std::vector<JVal> Hub::get(const char* ev) {
  collect();
  std::vector<JVal> out;
  for (auto& e : evs) {
    const JVal* x = e.get("ev");
    if (x && x->s == ev) out.push_back(e);
  }
  return out;
}

Hub& World::addHub(uint8_t last, uint8_t ch) {
  Node n;
  uint8_t m[6] = {0x30, 0xAE, 0xA4, 0x00, 0x00, last};
  memcpy(n.mac, m, 6);
  nodes.push_back(n);
  hubs.emplace_back(new Hub());
  Hub& h = *hubs.back();
  h.node = nodes.size() - 1;
  h.io.w = this;
  h.io.node = h.node;
  h.core.reset(new HubCore(h.io, m, "test-hub", ch));
  h.core->begin(now);
  h.collect();
  return h;
}

void World::restartHub(Hub& h, uint8_t ch) {
  h.core.reset(new HubCore(h.io, nodes[h.node].mac, "test-hub", ch));
  h.io.armSends.clear();
  h.io.dones.clear();   // the new boot counts its sends from 1 again
  h.io.queued = 0;
  h.core->begin(now);
  h.collect();
}

Buz& World::addBuzzer(const BuzzerStore& st) {
  Node n;
  uint8_t m[6] = {0x24, 0x6F, 0x28, 0x00, 0x00, (uint8_t)(buz.size() + 1)};
  memcpy(n.mac, m, 6);
  nodes.push_back(n);
  buz.emplace_back(new Buz());
  Buz& b = *buz.back();
  b.node = nodes.size() - 1;
  b.io.w = this;
  b.io.node = b.node;
  b.core.reset(new BuzzerCore(b.io, m, "test-buz", st, now));
  b.core->battery(4000, now);
  b.lastSample = now;
  return b;
}

void World::send(size_t from, const uint8_t* dest, const uint8_t* d, size_t n, uint64_t queueDelay) {
  framesSent++;
  const Node& s = nodes[from];
  if (!s.on) return;
  for (size_t i = 0; i < nodes.size(); i++) {
    if (i == from) continue;
    if (dest && !gsb::macEq(dest, nodes[i].mac)) continue;
    double loss = drop + s.extraDrop + nodes[i].extraDrop;
    int copies = 1 + (frand() < dup ? 1 : 0);
    for (int c = 0; c < copies; c++) {
      if (frand() < loss) continue;
      Pkt p;
      p.at = now + queueDelay + minDelay + (maxDelay > minDelay ? rnd() % (maxDelay - minDelay + 1) : 0);
      p.to = i;
      memcpy(p.src, s.mac, 6);
      p.ch = s.ch;
      p.d.assign(d, d + n);
      air.push_back(p);
    }
  }
}

void World::tickOnce() {
  now += step;
  // send-done reports first (on the ESP32 they come right after the frame left, before any answer to it)
  for (auto& h : hubs) {
    auto& q = h->io.dones;
    size_t k = 0;
    while (k < q.size() && q[k].at <= now) {
      h->core->onSendDone(q[k].no, q[k].at);
      k++;
    }
    q.erase(q.begin(), q.begin() + k);
  }
  // deliver what has arrived (in arrival order)
  std::vector<Pkt> due;
  std::vector<Pkt> rest;
  for (auto& p : air) (p.at <= now ? due : rest).push_back(p);
  air.swap(rest);
  std::stable_sort(due.begin(), due.end(), [](const Pkt& a, const Pkt& b) { return a.at < b.at; });
  for (auto& p : due) {
    Node& n = nodes[p.to];
    if (!n.on || n.ch != p.ch) continue;
    for (auto& h : hubs)
      if (h->node == p.to) {
        int rssi = hubRssiJitter > 0 ? -50 - (int)(rnd() % (uint32_t)(hubRssiJitter + 1)) : -50;
        h->core->onRadio(p.src, p.d.data(), p.d.size(), rssi, now);
      }
    for (auto& b : buz)
      if (b->node == p.to) b->core->onRadio(p.src, p.d.data(), p.d.size(), -55, now);
  }
  for (auto& bp : buz) {
    Buz& b = *bp;
    if (!nodes[b.node].on || b.silent) { b.lastSample = now; continue; }
    uint8_t mask = 0;
    uint64_t edges[gsb::BTN_COUNT] = {0, 0, 0, 0, 0};
    for (const auto& p : b.presses) {
      if (p.start > b.lastSample && p.start <= now) edges[p.btn] = p.start;   // interrupt saw the first contact
      if (now >= p.start && now < p.start + p.len) {
        uint64_t in = now - p.start;
        bool bounce = in < 3000 && (in / 500) % 2 == 1;   // contact bounce for 3 ms
        if (!bounce) mask |= (uint8_t)(1 << p.btn);
      }
    }
    b.core->buttons(now, mask, edges);
    b.lastSample = now;
    b.core->tick(now);
  }
  for (auto& h : hubs) {
    if (nodes[h->node].on) h->core->tick(now);
    h->collect();
  }
}

void World::run(uint64_t us) {
  uint64_t end = now + us;
  while (now < end) tickOnce();
}

void pairAll(World& w, Hub& h) {
  for (size_t i = 0; i < w.buz.size(); i++) {
    std::string mac = gsb::macToStr(w.nodes[w.buz[i]->node].mac);
    h.cmd(w, "{\"cmd\":\"assign\",\"mac\":\"" + mac + "\",\"bid\":" + std::to_string(i + 1) +
                 ",\"color\":\"#FF0000\"}");
  }
  w.run(300000);
}

}  // namespace sim
