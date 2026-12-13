// Buzzer firmware: thin hardware layer around gsb::BuzzerCore (all logic is in lib/gsb_core, tested on the PC).
// Board: donated "ESP32 WiFi Bluetooth Development Board with 18650 Battery Holder" (ESP32-WROOM-32). Pins: PINS.md.
#include <Arduino.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <Update.h>
#include <WiFi.h>
#include <driver/rmt.h>
#include <driver/rtc_io.h>
#include <esp_now.h>
#include <esp_ota_ops.h>
#include <esp_sleep.h>
#include <esp_wifi.h>
#include <mbedtls/ecdsa.h>
#include <mbedtls/sha256.h>
#include <mbedtls/version.h>

#include "fw_pubkey.h"
#include "gsb_buzzer.h"
#include "gsb_util.h"

namespace {

// ---- pins (PINS.md) ----
constexpr uint8_t PIN_BTN[gsb::BTN_COUNT] = {27, 25, 26, 32, 33};   // dome, A, B, C, D (to GND, pull-ups)
constexpr gpio_num_t PIN_DOME_RTC = GPIO_NUM_27;
constexpr uint8_t PIN_LED = 23;   // WS2812 chain: 0 main (thumb) button, 1 glow band, 2-5 A-D
constexpr uint8_t PIN_BATTERY = 34;                                 // ADC1_CH6, middle of the divider
constexpr float BATTERY_RATIO = 2.0f;                               // two equal resistors (hardware docs)
constexpr rmt_channel_t LED_RMT = RMT_CHANNEL_0;

const uint8_t BROADCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

struct RxFrame {
  uint8_t src[6];
  uint8_t len;
  int8_t rssi;
  uint64_t t;
  uint8_t d[gsb::FRAME_MAX];
};

QueueHandle_t g_rx;
gsb::RssiBySender g_rssi;   // only touched in the Wi-Fi task (sniffer and receive callbacks)
volatile uint64_t g_edge[gsb::BTN_COUNT] = {0, 0, 0, 0, 0};
portMUX_TYPE g_mux = portMUX_INITIALIZER_UNLOCKED;
Preferences g_prefs;
gsb::BuzzerCore* g_core = nullptr;
bool g_sleepRequested = false;
bool g_fwPending = false;
gsb::FwRequest g_fwReq;
bool g_verifyPending = false;
uint8_t g_lastPx[gsb::LED_COUNT][3];

// ---- interrupts / callbacks ----
void IRAM_ATTR onEdge(void* arg) {
  uint32_t i = (uint32_t)arg;
  uint64_t t = esp_timer_get_time();
  portENTER_CRITICAL_ISR(&g_mux);
  if (g_edge[i] == 0) g_edge[i] = t;   // keep the FIRST contact
  portEXIT_CRITICAL_ISR(&g_mux);
}

void onPromisc(void* buf, wifi_promiscuous_pkt_type_t type) {
  if (type != WIFI_PKT_MGMT) return;   // ESP-NOW frames are management (action) frames
  const wifi_promiscuous_pkt_t* p = (const wifi_promiscuous_pkt_t*)buf;
  uint8_t src[6];
  // only ESP-NOW frames, stored per sender (other networks' beacons would give a wrong RSSI)
  if (gsb::espNowSender(p->payload, p->rx_ctrl.sig_len, src)) g_rssi.put(src, (int8_t)p->rx_ctrl.rssi);
}

void handleRecv(const uint8_t* mac, const uint8_t* data, int len) {
  if (len <= 0 || len > (int)gsb::FRAME_MAX) return;
  RxFrame f;
  f.t = esp_timer_get_time();   // receive time: the base of the fair press time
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

// ---- WS2812 over RMT (40 MHz ticks: 25 ns) ----
void ledInit() {
  rmt_config_t cfg = RMT_DEFAULT_CONFIG_TX((gpio_num_t)PIN_LED, LED_RMT);
  cfg.clk_div = 2;
  rmt_config(&cfg);
  rmt_driver_install(LED_RMT, 0, 0);
}

void ledWrite(const uint8_t px[gsb::LED_COUNT][3]) {
  rmt_item32_t items[gsb::LED_COUNT * 24];
  size_t k = 0;
  for (uint8_t i = 0; i < gsb::LED_COUNT; i++) {
    const uint8_t grb[3] = {px[i][1], px[i][0], px[i][2]};
    for (uint8_t b = 0; b < 3; b++) {
      for (int bit = 7; bit >= 0; bit--) {
        bool one = (grb[b] >> bit) & 1;
        items[k].level0 = 1;
        items[k].duration0 = one ? 32 : 16;   // 0.8 us / 0.4 us high
        items[k].level1 = 0;
        items[k].duration1 = one ? 18 : 34;   // 0.45 us / 0.85 us low
        k++;
      }
    }
  }
  rmt_write_items(LED_RMT, items, k, true);
}

void ledsOff() {
  uint8_t px[gsb::LED_COUNT][3];
  memset(px, 0, sizeof px);
  ledWrite(px);
}

// ---- radio ----
void addPeer(const uint8_t* mac) {
  if (esp_now_is_peer_exist(mac)) return;
  esp_now_peer_info_t p;
  memset(&p, 0, sizeof p);
  memcpy(p.peer_addr, mac, 6);
  p.channel = 0;   // the current channel
  p.ifidx = WIFI_IF_STA;
  p.encrypt = false;
  esp_now_add_peer(&p);
}

void radioStart(uint8_t ch) {
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_ps(WIFI_PS_NONE);   // lowest delay; the radio stays on during a game (PLAN: power use)
  esp_wifi_set_promiscuous(true);
  wifi_promiscuous_filter_t filt = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT};
  esp_wifi_set_promiscuous_filter(&filt);
  esp_wifi_set_promiscuous_rx_cb(&onPromisc);
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
  esp_now_init();
  esp_now_register_recv_cb(onRecv);
  addPeer(BROADCAST);
}

void radioStop() {
  esp_now_deinit();
  esp_wifi_set_promiscuous(false);
}

class Io : public gsb::BuzzerIO {
 public:
  void radioSend(const uint8_t* dest, const uint8_t* data, size_t len) override {
    const uint8_t* to = dest ? dest : BROADCAST;
    addPeer(to);
    esp_now_send(to, data, len);   // a failed send is simply resent by the core
  }
  void setChannel(uint8_t ch) override { esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE); }
  void save(const gsb::BuzzerStore& s) override { g_prefs.putBytes("store", &s, sizeof s); }
  uint32_t random32() override { return esp_random(); }
  void requestSleep() override { g_sleepRequested = true; }
  void startFirmwareUpdate(const gsb::FwRequest& r) override {
    g_fwReq = r;
    g_fwPending = true;
  }
};
Io g_io;

// ---- deep sleep ----
void goSleep() {
  ledsOff();
  radioStop();
  WiFi.mode(WIFI_OFF);
  uint32_t t = millis();
  while (digitalRead(PIN_BTN[0]) == LOW && millis() - t < 5000) delay(10);   // don't wake straight away
  rtc_gpio_pullup_en(PIN_DOME_RTC);
  rtc_gpio_pulldown_dis(PIN_DOME_RTC);
  esp_sleep_enable_ext0_wakeup(PIN_DOME_RTC, 0);
  esp_deep_sleep_start();
}

// ---- firmware update over Wi-Fi (PROTOCOL.md C2) ----
bool verifySignature(const uint8_t hash[32], const uint8_t sig[64]) {
  mbedtls_ecp_group grp;
  mbedtls_ecp_point q;
  mbedtls_mpi r, s;
  mbedtls_ecp_group_init(&grp);
  mbedtls_ecp_point_init(&q);
  mbedtls_mpi_init(&r);
  mbedtls_mpi_init(&s);
  bool ok = mbedtls_ecp_group_load(&grp, MBEDTLS_ECP_DP_SECP256R1) == 0 &&
            mbedtls_ecp_point_read_binary(&grp, &q, GSB_FW_PUBKEY, sizeof GSB_FW_PUBKEY) == 0 &&
            mbedtls_mpi_read_binary(&r, sig, 32) == 0 && mbedtls_mpi_read_binary(&s, sig + 32, 32) == 0 &&
            mbedtls_ecdsa_verify(&grp, hash, 32, &q, &r, &s) == 0;
  mbedtls_mpi_free(&r);
  mbedtls_mpi_free(&s);
  mbedtls_ecp_point_free(&q);
  mbedtls_ecp_group_free(&grp);
  return ok;
}

uint8_t downloadAndCheck(const gsb::FwRequest& q) {
  if (!GSB_FW_PUBKEY_SET) return gsb::FWE_NO_KEY;
  WiFi.begin(q.ssid.c_str(), q.pass.c_str());
  uint32_t t = millis();
  while (WiFi.status() != WL_CONNECTED) {
    if (millis() - t > 30000) return gsb::FWE_WIFI;
    delay(100);
  }
  HTTPClient http;
  http.setTimeout(10000);
  if (!http.begin(q.url.c_str())) return gsb::FWE_HTTP;
  int code = http.GET();
  if (code != 200 || http.getSize() != (int)q.size) {
    http.end();
    return gsb::FWE_HTTP;
  }
  if (!Update.begin(q.size)) {
    http.end();
    return gsb::FWE_FLASH;
  }
  mbedtls_sha256_context sha;
  mbedtls_sha256_init(&sha);
#if MBEDTLS_VERSION_MAJOR >= 3
  mbedtls_sha256_starts(&sha, 0);
#else
  mbedtls_sha256_starts_ret(&sha, 0);
#endif
  WiFiClient* stream = http.getStreamPtr();
  static uint8_t buf[1024];
  uint32_t got = 0, last = millis();
  uint8_t err = gsb::FWE_NONE;
  while (got < q.size) {
    size_t avail = stream->available();
    if (avail) {
      size_t want = min(min(avail, sizeof buf), (size_t)(q.size - got));
      size_t n = stream->readBytes(buf, want);
      if (Update.write(buf, n) != n) { err = gsb::FWE_FLASH; break; }
#if MBEDTLS_VERSION_MAJOR >= 3
      mbedtls_sha256_update(&sha, buf, n);
#else
      mbedtls_sha256_update_ret(&sha, buf, n);
#endif
      got += n;
      last = millis();
    } else if (!http.connected() || millis() - last > 10000) {
      err = gsb::FWE_HTTP;
      break;
    } else {
      delay(1);
    }
  }
  uint8_t hash[32];
#if MBEDTLS_VERSION_MAJOR >= 3
  mbedtls_sha256_finish(&sha, hash);
#else
  mbedtls_sha256_finish_ret(&sha, hash);
#endif
  mbedtls_sha256_free(&sha);
  http.end();
  if (!err && memcmp(hash, q.sha256, 32) != 0) err = gsb::FWE_HASH;
  if (!err && !verifySignature(hash, q.sig)) err = gsb::FWE_SIG;
  if (err) {
    Update.abort();
    return err;
  }
  if (!Update.end(true)) return gsb::FWE_FLASH;   // switches the boot slot only now
  return gsb::FWE_NONE;
}

void runFirmwareUpdate() {
  g_fwPending = false;
  uint8_t px[gsb::LED_COUNT][3];
  memset(px, 0, sizeof px);
  px[0][2] = 40;   // dome blue while updating
  ledWrite(px);
  radioStop();
  uint8_t err = downloadAndCheck(g_fwReq);
  if (err == gsb::FWE_NONE) {
    g_prefs.putString("fwver", g_fwReq.fw.c_str());
    delay(100);
    ESP.restart();
  }
  WiFi.disconnect();
  radioStart(g_core->store().ch);
  g_core->fwFailed(err, esp_timer_get_time());
}

}  // namespace

void setup() {
  setCpuFrequencyMhz(80);   // enough for this job, saves battery
  for (uint8_t i = 0; i < gsb::BTN_COUNT; i++) {
    pinMode(PIN_BTN[i], INPUT_PULLUP);
    attachInterruptArg(PIN_BTN[i], onEdge, (void*)(uint32_t)i, FALLING);
  }
  rtc_gpio_deinit(PIN_DOME_RTC);   // after deep sleep the pin is still an RTC pin
  analogSetPinAttenuation(PIN_BATTERY, ADC_11db);
  ledInit();
  ledsOff();

  g_prefs.begin("gsb", false);
  gsb::BuzzerStore st;
  if (g_prefs.getBytesLength("store") == sizeof st) g_prefs.getBytes("store", &st, sizeof st);

  g_rx = xQueueCreate(24, sizeof(RxFrame));
  radioStart(st.ch);
  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  uint64_t now = esp_timer_get_time();
  g_core = new gsb::BuzzerCore(g_io, mac, GSB_FW_VERSION, st, now);
  if (st.paired) addPeer(st.hub);

  String done = g_prefs.getString("fwver", "");
  if (done.length()) {
    if (done == GSB_FW_VERSION) g_core->fwUpdatedTo(done.c_str());
    g_prefs.remove("fwver");
  }
  esp_ota_img_states_t state;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
      state == ESP_OTA_IMG_PENDING_VERIFY)
    g_verifyPending = true;
  memset(g_lastPx, 255, sizeof g_lastPx);
}

void loop() {
  static uint64_t nextBattery = 0, nextLed = 0;
  RxFrame f;
  while (xQueueReceive(g_rx, &f, 0) == pdTRUE) g_core->onRadio(f.src, f.d, f.len, f.rssi, f.t);

  uint64_t now = esp_timer_get_time();
  uint8_t mask = 0;
  uint64_t edges[gsb::BTN_COUNT];
  for (uint8_t i = 0; i < gsb::BTN_COUNT; i++) {
    portENTER_CRITICAL(&g_mux);
    edges[i] = g_edge[i];
    g_edge[i] = 0;
    portEXIT_CRITICAL(&g_mux);
    if (digitalRead(PIN_BTN[i]) == LOW) mask |= (uint8_t)(1 << i);
  }
  g_core->buttons(now, mask, edges);

  if (now >= nextBattery) {
    uint32_t mv = (uint32_t)(analogReadMilliVolts(PIN_BATTERY) * BATTERY_RATIO);
    g_core->battery((uint16_t)min<uint32_t>(mv, 65535), now);
    nextBattery = now + 2000000;
  }
  if (g_core->store().paired) addPeer(g_core->store().hub);   // new hub after pairing
  g_core->tick(now);

  if (now >= nextLed) {
    uint8_t px[gsb::LED_COUNT][3];
    g_core->render(now, px);
    if (memcmp(px, g_lastPx, sizeof px) != 0) {
      ledWrite(px);
      memcpy(g_lastPx, px, sizeof px);
    }
    nextLed = now + 20000;   // 50 Hz is plenty for blink/pulse
  }

  if (g_verifyPending) {   // new firmware after an update: keep it once the hub radio is heard
    if (g_core->hubHeard()) {
      esp_ota_mark_app_valid_cancel_rollback();
      g_verifyPending = false;
    } else if (millis() > 60000) {
      esp_ota_mark_app_invalid_rollback_and_reboot();
    }
  }
  if (g_fwPending) runFirmwareUpdate();
  if (g_sleepRequested) goSleep();
  vTaskDelay(1);   // ~1 ms loop; press times come from the interrupt, not from this loop
}
