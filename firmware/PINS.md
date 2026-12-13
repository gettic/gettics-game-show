# Buzzer pins (ESP32-WROOM-32)

Agreed with the hardware agent on 2026-12-11; LED chain updated the same day for the handheld buzzer (oval
variant C, `code\hardware\buzzer\`). The board is the donated "ESP32 WiFi Bluetooth Development Board
with 18650 Battery Holder"; the variant is **assumed, not yet confirmed on the real units**.

| Use | GPIO | Wiring | Notes |
|---|---|---|---|
| Main button (30 mm thumb button on the handheld buzzer; called `dome` in the protocol) | 27 | Button between pin and GND | Internal pull-up, active low. RTC pin: wakes the buzzer from deep sleep |
| Side button A | 25 | Button between pin and GND | Internal pull-up, active low |
| Side button B | 26 | Button between pin and GND | Internal pull-up, active low |
| Side button C | 32 | Button between pin and GND | Internal pull-up, active low |
| Side button D | 33 | Button between pin and GND | Internal pull-up, active low |
| LED data | 23 | To DIN of the first WS2812 | Driven by RMT. 6 LEDs, chain order: **0 = thumb button, 1 = glow band, 2 = A, 3 = B, 4 = C, 5 = D** (names and behaviour: `PROTOCOL.md` A4.2) |
| Battery level | 34 | Middle of a 2-resistor divider from the battery + to GND | ADC1_CH6. ADC2 can't be used while ESP-NOW runs. 11 dB attenuation, eFuse calibration |
| On-board LED | 16 (likely) | On the board | Not used by the game; may blink at boot. Confirm on the board |

- **LED power:** the WS2812 chain is powered from **3V3** (hardware agent's choice), so the 3.3 V data signal is in
  spec.
  - The firmware caps brightness (default `bright_max` 64/255, about 25 %) to save battery and stay within the
    3V3 regulator's current.
- **Battery divider:** the resistor values are in the hardware docs. The firmware reads the ratio from one constant
  (default 2.0, for two equal resistors), so other values only need that constant changed.
- **Pins not to use:**
  - 6-11: flash.
  - 0, 2, 5, 12, 15: strapping pins; holding a button on them at power-on can stop the board from booting.
  - 1, 3: USB serial, used for flashing.
  - 34-39 for buttons: input-only, with no internal pull-ups.
- **Free for later:**
  - I/O: 4, 13, 14, 17, 18, 19, 21, 22. (17 only exists on WROOM, not WROVER; 14 outputs a short signal at boot, so
    it's fine as an input.)
  - Input/ADC only: 35, 36, 39.
- **Hub radio** (BerryBase ESP32 NodeMCU, CP2102 or CH340 USB chip): no extra wiring, USB only. See `PROTOCOL.md` part C1.
  - **With an external antenna** (WROOM-32U board, antenna on the u.FL socket; chosen: Elecrow FPC sticker antenna,
    listed 4 dBi, inside the hub box): no pin changes. Build `pio run -e hub_radio_ext`, which caps the TX power
    (`GSB_HUB_TX_QDBM=64`, 16 dBm asked, the ESP32 gives 15 dBm) so power + antenna gain stays within 20 dBm EIRP.
    For another antenna: cap = (20 - gain in dBi) x 4. Boards with the antenna on the PCB use `hub_radio`
    (no cap). The buzzer firmware is the same either way.
  - Many WROOM-32U boards use a **CH340** USB chip (`1A86:7523`) instead of the CP2102; both chips work, the radio is found by its hello role (`PROTOCOL.md` A2).
