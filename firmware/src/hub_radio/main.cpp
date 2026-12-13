// Hub radio firmware: thin hardware layer around gsb::HubCore (all logic is in lib/gsb_core, tested on the PC).
// Board: ESP32 NodeMCU with CP2102 (USB 10C4:EA60) or CH340 on the Pi's USB, or a WROOM-32U board with an external/FPC
// antenna (build env hub_radio_ext: TX power capped). Serial: 921600 8N1, one JSON line per message.
#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "gsb_hub.h"
#include "gsb_util.h"

namespace {

const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

struct RxFrame {
  uint8_t src[6];
  uint8_t len;
  int8_t rssi;
  uint64_t t;
  uint8_t d[gsb::FRAME_MAX];
};

QueueHandle_t g_rx;
QueueHandle_t g_sendDone;     // time (us) of each finished send, in send order
gsb::RssiBySender g_rssi;     // only touched in the Wi-Fi task (sniffer and receive callbacks)
Preferences g_prefs;
gsb::HubCore* g_core = nullptr;
uint32_t g_queued = 0;        // frames handed to ESP-NOW (same count as HubCore's send numbers)
uint32_t g_done = 0;          // send-done reports passed to HubCore
uint32_t g_lastSendMs = 0;

void onPromisc(void* buf, wifi_promiscuous_pkt_type_t type) {
  if (type != WIFI_PKT_MGMT) return;
  const wifi_promiscuous_pkt_t* p = (const wifi_promiscuous_pkt_t*)buf;
  uint8_t src[6];
  // only ESP-NOW frames, stored per sender (other networks' beacons would give a wrong RSSI)
  if (gsb::espNowSender(p->payload, p->rx_ctrl.sig_len, src)) g_rssi.put(src, (int8_t)p->rx_ctrl.rssi);
}

void handleRecv(const uint8_t* mac, const uint8_t* data, int len) {
  if (len <= 0 || len > (int)gsb::FRAME_MAX) return;
  RxFrame f;
  f.t = esp_timer_get_time();
  memcpy(f.src, mac, 6);
  f.len = (uint8_t)len;
  f.rssi = g_rssi.get(mac);
  memcpy(f.d, data, len);
  xQueueSend(g_rx, &f, 0);
}

#if ESP_IDF_VERSION_MAJOR >= 5
void onRecv(const esp_now_recv_info_t* info, const uint8_t* data, int len) { handleRecv(info->src_addr, data, len); }
#else
void onRecv(const uint8_t* mac, const uint8_t* data, int len) { handleRecv(mac, data, len); }
#endif

// Called by ESP-NOW once a frame has left (broadcast: right after sending), in send order.
void onSent(const uint8_t* mac, esp_now_send_status_t status) {
  (void)mac;
  (void)status;
  uint64_t t = esp_timer_get_time();
  xQueueSend(g_sendDone, &t, 0);
}

class Io : public gsb::HubIO {
 public:
  bool radioSend(const uint8_t* data, size_t len) override {
    // a report went missing (queue full): after a quiet moment, all earlier sends are surely done, so line the
    // counts up again instead of matching every later report to the wrong frame
    uint32_t ms = millis();
    if (g_done != g_queued && ms - g_lastSendMs > 200 && uxQueueMessagesWaiting(g_sendDone) == 0) g_done = g_queued;
    g_lastSendMs = ms;
    if (esp_now_send(BROADCAST, data, len) != ESP_OK) return false;
    g_queued++;
    return true;
  }
  void setChannel(uint8_t ch) override {
    esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
    if (g_prefs.getUChar("ch", 1) != ch) g_prefs.putUChar("ch", ch);   // keep the channel over a restart
  }
  void serialWrite(const std::string& line) override { Serial.write((const uint8_t*)line.data(), line.size()); }
  uint32_t random32() override { return esp_random(); }
};
Io g_io;

}  // namespace

void setup() {
  Serial.setRxBufferSize(4096);
  Serial.setTxBufferSize(8192);
  Serial.begin(921600);
  g_prefs.begin("gsbhub", false);
  uint8_t ch = g_prefs.getUChar("ch", 1);
  if (ch < 1 || ch > 13) ch = 1;

  g_rx = xQueueCreate(48, sizeof(RxFrame));
  g_sendDone = xQueueCreate(64, sizeof(uint64_t));
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_ps(WIFI_PS_NONE);
#ifdef GSB_HUB_TX_QDBM
  // TX power cap for a hub with an external/FPC antenna, so power + antenna gain stays within 20 dBm EIRP
  // (platformio.ini env hub_radio_ext). In 0.25 dBm steps; the ESP32 rounds down to its own levels.
  esp_wifi_set_max_tx_power(GSB_HUB_TX_QDBM);
#endif
  esp_wifi_set_promiscuous(true);
  wifi_promiscuous_filter_t filt = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT};
  esp_wifi_set_promiscuous_filter(&filt);
  esp_wifi_set_promiscuous_rx_cb(&onPromisc);
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
  esp_now_init();
  esp_now_register_recv_cb(onRecv);
  esp_now_register_send_cb(onSent);
  esp_now_peer_info_t p;
  memset(&p, 0, sizeof p);
  memcpy(p.peer_addr, BROADCAST, 6);
  p.channel = 0;
  p.ifidx = WIFI_IF_STA;
  esp_now_add_peer(&p);

  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  g_core = new gsb::HubCore(g_io, mac, GSB_FW_VERSION, ch);
  g_core->begin(esp_timer_get_time());
}

void loop() {
  bool busy = false;
  static char buf[256];
  int n;
  while ((n = Serial.available()) > 0) {
    n = Serial.readBytes(buf, min(n, (int)sizeof buf));
    g_core->onSerialBytes(buf, n, esp_timer_get_time());
    busy = true;
  }
  // send-done reports first: a frame's send-done always comes before any answer to it
  uint64_t sentAt;
  while (xQueueReceive(g_sendDone, &sentAt, 0) == pdTRUE) {
    if (g_done != g_queued) g_core->onSendDone(++g_done, sentAt);
    busy = true;
  }
  RxFrame f;
  while (xQueueReceive(g_rx, &f, 0) == pdTRUE) {
    g_core->onRadio(f.src, f.d, f.len, f.rssi, f.t);
    busy = true;
  }
  g_core->tick(esp_timer_get_time());
  if (!busy) vTaskDelay(1);
}
