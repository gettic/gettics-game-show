// Hub radio firmware: thin hardware layer around gsb::HubCore (all logic is in lib/gsb_core, tested on the PC).
// Board: ESP32 NodeMCU with CP2102 (USB 10C4:EA60) on the Pi's USB. Serial: 921600 8N1, one JSON line per message.
#include <Arduino.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>

#include "gsb_hub.h"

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
volatile int8_t g_lastRssi = 0;
Preferences g_prefs;
gsb::HubCore* g_core = nullptr;

void onPromisc(void* buf, wifi_promiscuous_pkt_type_t type) {
  if (type != WIFI_PKT_MGMT) return;
  g_lastRssi = ((const wifi_promiscuous_pkt_t*)buf)->rx_ctrl.rssi;
}

void handleRecv(const uint8_t* mac, const uint8_t* data, int len) {
  if (len <= 0 || len > (int)gsb::FRAME_MAX) return;
  RxFrame f;
  f.t = esp_timer_get_time();
  memcpy(f.src, mac, 6);
  f.len = (uint8_t)len;
  f.rssi = g_lastRssi;
  memcpy(f.d, data, len);
  xQueueSend(g_rx, &f, 0);
}

#if ESP_IDF_VERSION_MAJOR >= 5
void onRecv(const esp_now_recv_info_t* info, const uint8_t* data, int len) { handleRecv(info->src_addr, data, len); }
#else
void onRecv(const uint8_t* mac, const uint8_t* data, int len) { handleRecv(mac, data, len); }
#endif

class Io : public gsb::HubIO {
 public:
  void radioSend(const uint8_t* data, size_t len) override { esp_now_send(BROADCAST, data, len); }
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
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_ps(WIFI_PS_NONE);
  esp_wifi_set_promiscuous(true);
  wifi_promiscuous_filter_t filt = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT};
  esp_wifi_set_promiscuous_filter(&filt);
  esp_wifi_set_promiscuous_rx_cb(&onPromisc);
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
  esp_now_init();
  esp_now_register_recv_cb(onRecv);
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
  RxFrame f;
  while (xQueueReceive(g_rx, &f, 0) == pdTRUE) {
    g_core->onRadio(f.src, f.d, f.len, f.rssi, f.t);
    busy = true;
  }
  g_core->tick(esp_timer_get_time());
  if (!busy) vTaskDelay(1);
}
