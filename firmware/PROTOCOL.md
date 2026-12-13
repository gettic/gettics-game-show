# Gettic's Game Show: radio protocol

Protocol version: **1** (draft, 2026-12-11). Owner: firmware agent. The show agent (`code\hub\`) depends on part A;
any change to part A goes through the manager to the show agent.

- **Part A:** serial link, hub radio ESP32 <-> Raspberry Pi (JSON lines).
- **Part B:** radio link, hub radio <-> buzzers (ESP-NOW, binary). Internal to the firmware, documented here so
  the fake radio can behave the same way.
- **Part C:** updates (flashing the hub radio from the Pi, buzzer updates over Wi-Fi).

## Roles (who decides what)

- **The Pi decides everything about the game:** who was first, lockouts, answer change allowed or locked
  (`choice_answer_change`, default `locked` = first press counts), points, which lights show what.
- **The hub radio only delivers:** it forwards **every** press (dome or A-D, armed or not) with its corrected press
  time, confirms and resends, removes duplicates, runs pairing and channel changes, and passes LED and mode commands
  to the buzzers. It has no game rules.
- **Buzzers report every press** and show what they are told. Local feedback (an instant flash on the pressed
  button) is only a look; it never decides anything.

---------------------------------------------------------------------------------------------------------------------

## Part A: serial link (hub radio <-> Pi)

### A1. Line format

- USB serial, **921600 baud, 8N1**, no flow control.
- One JSON object per line, UTF-8, ending in `\n` (`\r\n` is accepted). **Max 512 bytes per line** including the
  newline. The radio answers longer lines with `err` code `line_too_long`.
- Radio -> Pi lines have `"ev"`; Pi -> radio lines have `"cmd"`.
- **Ignore what you don't understand:**
  - Lines that aren't valid JSON are skipped. The ESP32 boot ROM prints some text when the radio resets.
  - Unknown `ev` values and unknown fields are skipped too.
  - The radio answers an unknown `cmd` with `err` code `unknown_cmd`.
- Field names and values:
  - Buzzer ID is `bid`, an integer from 1 to 65534. 0 means "not assigned yet".
  - MAC addresses look like `"AA:BB:CC:DD:EE:FF"` (uppercase).
  - Buttons are `"dome"`, `"A"`, `"B"`, `"C"`, `"D"`. Later variants may add more names; their `pair_req` lists the
    buttons they have.
  - Colors look like `"#RRGGBB"`.
  - Times: `t_us` is in microseconds, `*_ms` in milliseconds, `*_s` in seconds.

### A2. Finding the port and connecting

- Hub radio board: **BerryBase ESP32 NodeMCU with a CP2102 USB chip -> USB VID:PID `10C4:EA60`** (assumed from the
  product type, not checked on the real board). A WROOM-32U board (build `hub_radio_ext`) often has a CH340/CH34x
  chip instead (`1A86:7523`, or CH9102). **Both chip families are accepted for the hub radio.**
- The Pi never picks the radio by its USB chip. It tries every USB serial port: the last port that answered as the
  radio first, then CP210x ports, then CH34x ports, then any other. It accepts a port only once a `hello` with
  `"role":"hub_radio"` arrives. (Code: `radio.py` list_ports and CHIP_ORDER.)
  - The donated buzzer boards also use a CH340 chip. A buzzer plugged in to charge answers with another role, so it
    is skipped and never used as the radio. It may restart briefly while it is probed.
  - Flashing the radio (C1): the Pi flashes the port the running hub found the radio on (by its `hello` role),
    CP210x or CH34x alike. Only if the hub doesn't know the port does it fall back to a CP2102 port. It never
    flashes a CH340 port by chip alone, because a buzzer can have the same chip. A CH340 radio that doesn't answer
    at all must be flashed by hand (docs/flashing.md).
- Opening the port may reset the ESP32: NodeMCU boards reset on the DTR/RTS lines. That is harmless; the radio
  keeps no game state that matters.
- **Connect / reconnect sequence (Pi side):**
  1. Open the port and wait up to 2 s for `hello`. If it doesn't come (the board didn't reset), send
     `{"cmd":"info","id":N}` and the radio sends `hello` again.
  2. Check `proto`. If the major version differs, show "radio firmware needs updating" and offer the flash (C1).
  3. Send `sync` with the last event number (`n`) and `boot` you saw.
     - **Same `boot`:** the radio replays every numbered event after that `n` from its ring buffer (the last 256
       events). Nothing is lost while the cable was out.
     - **Different `boot`** (the radio restarted): the replay starts from its first event. The Pi then also:
       - sends `list` to learn which buzzers are present;
       - sends `config` again (the radio's settings aren't saved over a restart);
       - re-arms any open round with a **new** round number (see A5, `t_us` may be `null`).
  4. If no `hb` arrives for 3 s: show "Radio lost, reconnecting" and reopen the port every 2 s.

### A3. Events (radio -> Pi)

Every event except `hello`, `hb`, `ok`, `err` and `log` has an increasing number `n`. It starts at 1 after each
radio boot, and is used by `sync`.

| `ev` | Fields | When |
|---|---|---|
| `hello` | `role:"hub_radio"`, `proto:1`, `fw:"0.1.0"`, `mac`, `ch` (1-13), `boot` (8 hex chars, random per boot), `n` (last event number), `max_line:512` | At boot, on `info` |
| `hb` | `n`, `up_s`, `ch`, `buzzers` (how many seen in the last 6 s), `txq` (radio send queue fill, %) | Every 1 s |
| `ok` | `id` (+ answer fields for some commands) | Command accepted |
| `err` | `id`, `code`, `msg` | Command refused (`bad_json`, `line_too_long`, `unknown_cmd`, `bad_args`, `busy`, `unknown_bid`) |
| `press` | `n`, `bid`, `mac`, `round`, `btn`, `t_us`, `press_no`, `rssi` | Every button press of every buzzer (details in A5) |
| `status` | `n`, `bid`, `mac`, `bat_pct`, `bat_mv`, `rssi` (hub's reading), `rssi_b` (buzzer's reading of the hub), `fw`, `up_s` | Every 10 s per buzzer, and at once when battery % changes by 5 or more |
| `pair_req` | `n`, `mac`, `bid` (current one, 0 = none), `fw`, `btns` (list), `leds` (count of lights: 6 for the handheld buzzer, A4.2) | A buzzer asks to pair (see A6) |
| `assigned` | `n`, `mac`, `bid` | The buzzer confirmed `assign` and saved it |
| `buzzer_lost` | `n`, `bid`, `mac`, `last_seen_ms` | Nothing heard from that buzzer for 6 s |
| `buzzer_back` | `n`, `bid`, `mac` | Heard again after `buzzer_lost` |
| `buzzer` | `n`, `bid`, `mac`, `fw`, `bat_pct`, `rssi`, `last_seen_ms` | One line per known buzzer, in answer to `list` |
| `delivery` | `n`, `id` (the command's id), `acked` (list of bid), `missing` (list of bid); `acked_more` / `missing_more` (count left out) only when a list would make the line too long | After commands sent to buzzers; see A4 |
| `range` | `n`, `bid`, `rssi`, `rssi_b`, `loss_pct`, `rssi_min`, `rssi_avg` | Every 1 s during `range_test`. `rssi`/`rssi_b` = last pong; `rssi_min`/`rssi_avg` = lowest and average (rounded) of the hub's readings of this second's pongs, `null` if none came. Optional: older radios don't send them |
| `fw` | `n`, `bid`, `state` (`accepted`, `downloading`, `done`, `failed`), `pct`, `fw`, `err` | Buzzer update progress (C2) |
| `log` | `level` (`info`, `warn`, `error`), `msg` | Diagnostics only, never needed for the game |

### A4. Commands (Pi -> radio)

Every command has `id`, an integer the Pi picks (0 to 2^31-1; 0 is fine for `info`). The radio echoes it in
`ok` or `err` within 100 ms. Errors for lines that can't be read at all (`bad_json`, `line_too_long`) have `id` 0.

- **`ok` means the command was accepted and queued.** For commands sent to buzzers, delivery is reported later in
  one `delivery` event:
  - It comes once every targeted buzzer has confirmed, or after 1 s, whichever is first.
  - `missing` lists buzzers that didn't confirm. The radio keeps resending to them in the background (every
    200 ms, for up to 30 s) until they confirm or a newer command of the same kind replaces it.
  - The radio holds up to 96 commands in flight; beyond that it answers `err` `busy`.
- `to` selects the buzzers: `"all"` or a list of `bid`s. It defaults to `"all"`.
- "All" means every buzzer heard in the last 6 s.

| `cmd` | Arguments | What it does |
|---|---|---|
| `info` | none | Radio sends `hello` again |
| `sync` | `after` (last `n` seen, 0 = none), `boot` (last boot seen, or `""`) | Replays numbered events after `after` (A2) |
| `list` | none | One `buzzer` event per known buzzer, then `ok` |
| `config` | optional: `bright_max` (0-255, default 64 = about 25 %), `status_s` (default 10), `lost_s` (default 6) | Radio settings; `bright_max` is sent on to all buzzers |
| `arm` | `round` (1-65535, must change each time), `mode` (`"buzz"`, `"choice"`, `"truefalse"`; only picks which buttons get local feedback), `feedback` (`"none"`, `"flash"` = short white flash of the pressed button, `"hold"` = the first press of the round stays lit and the other answer buttons dim to a quarter), `leds` (optional, same form as in `led`, applied the moment the round starts), `to` | Starts a round: sets the time zero for `t_us` (A5). See A4.1 for what happens to buzzers not in `to` |
| `lock` | `round`, `to` | Round closed on the buzzers (local feedback stops). Later presses are still reported, with `round:0` |
| `led` | `to`, `leds`: a list (max 8) of `{"i":<light>, "c":"#RRGGBB", "fx":"solid"\|"blink"\|"pulse"\|"off"\|"auto", "ms":period}` | Sets lights. `i` is a light **name** (`"dome"`, `"band"`, `"A"`-`"D"`, recommended) or an index 0-15 (table in A4.2); unknown names get `err` `bad_args`, higher indexes are ignored by buzzers that don't have them. `c` may be left out for `off` and `auto`. `fx` defaults to `solid`; `ms` defaults to 500 (blink) / 1500 (pulse). `auto` = back to the normal look (A4.2). Colors are full scale; buzzers scale them down to `bright_max` |
| `reveal` | `round`, `right` (color, default `"#00FF00"`), `wrong` (color, default `"#FF0000"`), `correct` (`"A"`-`"D"` or `"dome"`), `picks` (object `{"<bid>":"B", ...}`: the answer the Pi counted per buzzer) | Each buzzer lights the correct button in `right` and turns the other answer buttons off; if its counted pick differs, that button goes `wrong`; the dome shows right or wrong. Buzzers without a pick only show the correct one |
| `pair_mode` | `on` (true/false), `s` (auto-off after this many seconds, 1-3600, default 120) | Opens pairing (A6) |
| `assign` | `mac`, `bid`, `color` (player color, shown on the dome when idle, default white) | Gives a buzzer its ID; it saves the ID and this radio's MAC. See A4.1 |
| `unassign` | `mac` | Buzzer forgets its ID and hub, back to unpaired |
| `identify` | `to` | Buzzers blink white for 3 s (to find a buzzer in a pile) |
| `set_channel` | `ch` (1-13) | All buzzers switch, then the radio switches (after 300 ms); `ok` comes after the switch. While one is running, another gets `err` `busy`. Lost buzzers find it again by scanning (B5). The radio keeps its channel over a restart |
| `range_test` | `bid`, `s` (seconds, 0-120, default 30; 0 stops) | The radio pings that buzzer 20 times/s; `range` events every 1 s |
| `sleep` | `to` | Buzzers go to deep sleep. **They can only wake by a dome press** (no radio wake-up from deep sleep) |
| `fw_update` | see C2 | Buzzer firmware update over Wi-Fi |

Example:
```
Pi:    {"cmd":"arm","id":41,"round":12,"mode":"choice","feedback":"flash","leds":[{"i":"A","c":"#FF8000"},{"i":"B","c":"#00C8FF"},{"i":"C","c":"#FF40A0"},{"i":"D","c":"#20E040"}]}
Radio: {"ev":"ok","id":41}
Radio: {"ev":"delivery","n":310,"id":41,"acked":[1,2,3,5],"missing":[4]}
Radio: {"ev":"press","n":311,"bid":3,"mac":"24:6F:28:01:02:03","round":12,"btn":"B","t_us":2183402,"press_no":1,"rssi":-58}
```
Answer colors (A orange, B cyan, C pink, D green) and every other color come from the Pi (theme). The firmware
only has built-in colors for power-on battery level, low-battery warning and pairing.

### A4.1 Answers to the show agent's questions (2026-12-11)

1. **Light for the buzz winner: use `led`, no separate command.** Send it to the winner's `"dome"` with
   `fx:"blink"`. The glow band flashes along with it by itself (A4.2).
   - **How long lights last:** lights set by `led` or `reveal` stay until one of these:
     - the next `arm` (any `arm` resets the lights of every buzzer that hears it, listed in `to` or not);
     - a `led` with `fx:"auto"` for that light.
   - So when a question ends without a new round, send
     `{"cmd":"led","leds":[{"i":"dome","fx":"auto"},{"i":"A","fx":"auto"},...]}`.
2. **`assign` again with the same `bid` only changes the color.** The buzzer keeps its round and its waiting
   presses, and only writes flash when something really changed. The radio answers `ok`, `assigned` and `delivery`
   again.
   - **Different `bid`:** the buzzer drops its current round and its unconfirmed presses (they were made under the
     old ID).
   - **The real radio never answers `unknown_bid`** for a MAC it hasn't heard (the fake radio does). It tries for
     1 s, reports the buzzer in `delivery.missing`, and keeps trying in the background for 30 s.
   - **Which `assign` a buzzer accepts:**
     - any radio's, while it is unpaired;
     - its own radio's;
     - another radio's only within 60 s after the player held the dome 3 s while that radio had pairing open.
   - This keeps two game sets at one party apart.
3. **`arm` with a `to` list leaves every other buzzer unarmed:** round 0, so their presses come with `round:0` and
   `t_us:null`, and their lights are reset.
   - `to:[]` disarms everyone. `ok` and an empty `delivery` come at once.
   - `delivery` only lists the buzzers in `to`.

### A4.2 Lights (the single source for the LED layout)

The handheld buzzer (oval variant C) has one WS2812 chain with 6 lights. Use the **names** in commands; the
numbers are the chain order (PINS.md) and are what goes over the radio.

| Name | Index | Light | Normal look (`auto`, and after every `arm`) |
|---|---|---|---|
| `"dome"` | 0 | 30 mm thumb button (main button; replaces the 60 mm dome, same pin and the same button name `dome`) | player color from `assign`. Before pairing: slow white pulse. Hub lost: slow blink |
| `"band"` | 1 | translucent glow band under the thumb button | **copy of the main button**, whatever it shows |
| `"A"` `"B"` `"C"` `"D"` | 2 3 4 5 | the 4 side buttons | dark |

- **The band follows the main button.** It shows exactly what the main button shows:
  - the player color (from `assign`);
  - the winner `blink`;
  - `reveal`'s right/wrong;
  - pairing, battery and identify looks.

  So the hub never has to send anything for it.
- **Setting the band on its own:** a `led` with `"i":"band"` gives it its own color/effect. That lasts until
  `{"i":"band","fx":"auto"}` or the next `arm`, which hands it back to the main button.
- **`reveal` doesn't touch the band:**
  - the answer buttons show right/wrong;
  - the main button shows right or wrong (if the buzzer had a pick);
  - so the band shows the same as the main button.
- **`feedback`:**
  - `"hold"` dims only the other answer buttons (A-D), never the main button or the band;
  - `"flash"` flashes the pressed button (on the main button, the band flashes with it).
- **Button names are unchanged:** `"dome"` and `"A"`-`"D"`, with `press.btn` 0 = dome, 1-4 = A-D over the radio.
  - Light index ≠ button number: button A is light 2.
### A5. Presses and fair timing

- **Time zero of a round** = the moment the radio sends the **first** copy of `arm`.
  - The radio resends `arm` every 20 ms until all targets confirm, and notes when it sent each copy: the moment
    the copy left the radio (ESP-NOW send-done), so a copy that waited in the radio's queue doesn't shift times.
  - The buzzer measures its press, in microseconds, from the copy it received first. It stamps the time at the
    first button contact (interrupt), so resends and radio delays don't change the time.
  - The radio adds the offset of that copy, and `t_us` = time since time zero.
  - Clock drift between boards is about 20 ppm, so 0.6 ms over a 30 s question.
- `round` is the armed round number. Presses while no round is armed (lobby, between questions, after `lock`)
  are still sent with `round:0` and `t_us:null`. The Pi uses them for "press to join" or ignores them.
- `t_us:null` also happens in a round if the radio restarted after arming and so lost the copy times. The Pi then
  falls back to arrival order and should re-arm with a new round.
- `press_no` counts presses of one buzzer within one round: 1, 2, 3...
  - With `choice_answer_change = locked`, the Pi uses the lowest `press_no`.
  - With `changeable`, it uses the highest one received before the timer ends.
  - Presses can arrive late, e.g. after a few seconds of interference. Their `t_us` is still the true press time,
    so the Pi should order by `t_us`, not by arrival.
  - For `round:0` presses, `press_no` is counted by the radio per buzzer, and starts again at 1 after each radio
    boot.
- **No doubles:**
  - The radio forwards each `(mac, round, press_no)` once.
  - After a radio restart, a press whose confirmation was lost could come again. **The Pi must also ignore
    repeats** of the same `(mac, round, press_no)`; for `round:0` presses that's `(mac, press_no)` within the boot.
- **No losses:** a buzzer resends a press until the radio confirms it. The radio confirms only after writing the
  event to serial, and keeps it in the replay buffer.

### A6. Pairing

1. The Pi sends `pair_mode on`. The radio adds "pairing open" to its beacon.
2. A buzzer sends `PAIR_REQ` when either of these is true, and the radio forwards it as `pair_req`:
   - it has no ID (or no hub) and someone presses the dome;
   - its dome is held for 3 s while pairing is open (re-pairing).
3. The Pi decides the `bid` and color (`join_mode`) and sends `assign`. The buzzer saves them, plus this radio's
   MAC, in flash; the radio then reports `assigned`.
4. **A buzzer only obeys the radio it is paired to.** Two game sets at the same LAN party don't mix. The radio
   forwards frames from any buzzer; the Pi ignores MACs it doesn't know (except for `pair_req`).

### A7. Timing and load

- Rates:
  - `hb` once a second.
  - `status` every 10 s per buzzer.
  - Presses as they happen.
- A full press burst from 20 buzzers is about 2.5 kB, which takes about 30 ms at 921600 baud.
- Battery `bat_pct` comes from `bat_mv` using a Li-ion discharge curve (4.15 V = 100 %, 3.30 V = 0 %).
  - At 3.30 V the buzzer blinks red, sends a last `status` with `bat_pct:0`, then sleeps to protect the cell.

---------------------------------------------------------------------------------------------------------------------

## Part B: radio link (hub radio <-> buzzers, ESP-NOW)

### B1. Frames

Code: `lib/gsb_core/src/gsb_frames.h`. Payload max 250 bytes, little-endian.

- **Radio -> buzzers:** ESP-NOW broadcast, so there is no peer-list limit and far more than 20 buzzers are
  possible.
- **Buzzer -> radio:** unicast to its own radio, so other game sets nearby don't hear it. `PAIR_REQ` is broadcast.
- The sender's MAC comes from ESP-NOW.

Header (12 bytes):

| Field | Size | Meaning |
|---|---|---|
| `magic` | 1 | `0x47` |
| `ver` | 1 | Protocol version, 1 |
| `type` | 1 | See B2 |
| `flags` | 1 | Reserved, 0 |
| `seq` | 2 | Sender's counter, used for confirmations and removing duplicates (0 = frame is never confirmed) |
| `bid` | 2 | Sender's ID (buzzer; 0 = unpaired). 0 from the radio |
| `round` | 2 | Round the frame belongs to, 0 = none |
| `boot` | 2 | Random per boot of the sender; `(mac, boot, seq)` identifies a frame, so a restart never makes a new frame look like an old one |

Frames with the wrong magic or version, or too short, are dropped.

**Common parts used below:**
- **targets:** a count `n` (u8), then `n` x bid (u16). `n = 0` means all; at most 64.
- **led block:** a count (u8), then that many x (index u8, R G B, fx u8, period ms u16).
  - fx values: 0 off, 1 solid, 2 blink, 3 pulse, 4 auto.
- **string:** a length (u8), then the bytes.

### B2. Types

| Code | Name | Direction | Payload |
|---|---|---|---|
| 0x01 | BEACON | H -> all, every 500 ms (seq 0) | channel u8, flags u8 (bit 0 = pairing open), hub uptime ms u32; header `round` = last armed round |
| 0x02 | PAIR_REQ | B -> all (broadcast) | fw string, button mask u8 (bit i = button i), LED count u8 |
| 0x03 | ASSIGN | H -> B | target MAC, bid u16, color RGB, channel u8 |
| 0x04 | ACK | both (seq 0) | target MAC, `seq` being confirmed u16, result u8 (0) |
| 0x05 | ARM | H -> targets | targets, copy number k u16, mode u8 (0 buzz, 1 choice, 2 truefalse), feedback u8 (0 none, 1 flash, 2 hold), led block |
| 0x06 | PRESS | B -> H | button u8 (0 dome, 1-4 A-D), copy k u16, elapsed us since copy k u32, press_no u16; header `round` = armed round or 0 |
| 0x07 | LOCK | H -> targets | targets |
| 0x08 | LED | H -> targets | targets, led block (max 8) |
| 0x09 | REVEAL | H -> all | correct button u8, right RGB, wrong RGB, count u8, count x (bid u16, pick u8); up to 60 picks per frame, more = several frames with the same round |
| 0x0A | STATUS | B -> H, every 2 s (seq 0) | battery mV u16, RSSI of the last beacon i8, uptime s u32, fw string |
| 0x0B | SET_CHANNEL | H -> all | new channel u8, switch after ms u16 (counts down in each resend) |
| 0x0C | PING | H -> target (seq 0) | targets, counter u16 |
| 0x0D | SLEEP | H -> targets | targets |
| 0x0E | IDENTIFY | H -> targets | targets |
| 0x0F | CONFIG | H -> all | bright_max u8 |
| 0x10 | UNASSIGN | H -> B | target MAC |
| 0x11 | FW_UPDATE | H -> targets | targets, update id u16, part u8, parts u8, length u8, bytes (part of the request, C2) |
| 0x12 | FW_RESULT | B -> H | state u8 (0 accepted, 1 downloading, 2 done, 3 failed), percent u8, error u8, fw string |
| 0x13 | PONG | B -> H (seq 0) | counter u16, RSSI of the ping i8 |

### B3. Resends and confirmations

- **Buzzer -> radio** (PRESS, PAIR_REQ, FW_RESULT):
  - Resent every 15 ms plus a random 0-10 ms until ACKed. After 2 s the gap grows to 100 ms.
  - The random part keeps buzzers that pressed together from colliding again and again.
  - Never given up while the buzzer is awake.
  - Up to 16 wait in the queue. If it is full, the oldest `round:0` press is dropped first. A round's first press
    (`press_no` 1) is never dropped for a later one.
  - Only the buzzer's own radio may confirm a press. Any radio may confirm a PAIR_REQ.
- **Radio -> buzzers** (everything except BEACON, PING):
  - Resent every 20 ms until each target ACKs. After 1 s the result goes to the Pi in `delivery` (A4).
  - Then every 200 ms to the missing ones, for up to 30 s.
  - ARM copies are numbered (copy k), and the radio notes the send time of each copy.
- **Each buzzer ACKs every copy,** but acts on a `(boot, seq)` only once; it keeps the last 32.
  - Buzzers not in an ARM's target list don't ACK it. They disarm.
- **The radio removes duplicates per buzzer** by `(boot, seq)` and by `(round, press_no)` (A5). It ACKs a
  repeat, but doesn't forward it.

### B4. Buzzer behavior that affects the protocol

- **Debounce:** the time is taken at the first contact. The button must stay pressed 15 ms to count, and must be
  released for 30 ms before it can count again.
- **Holding buttons:** holding a button gives no repeats. If two buttons are pressed together, each counts as its
  own press, in order of contact.
- **Every press is sent;** the `arm` `feedback` setting only changes the local light.
- **Idle:**
  - With no beacon from its radio for 10 minutes, a buzzer goes to deep sleep. It wakes on a dome press.
  - Before pairing, the same applies after 5 minutes.

### B5. Channel

- Default channel 1. The channel is saved in each buzzer (from `ASSIGN` or `SET_CHANNEL`).
- A paired buzzer that hears no beacon from its radio for 3 s listens on channels 1-13 in turn, 600 ms each, until
  it finds its radio, then stays there.

### B6. Security (v1 limits)

ESP-NOW frames in v1 are **not encrypted or signed**. Someone with an ESP32 in range could fake presses or LED
commands. That is acceptable for a party game; it may be added later. Firmware updates are protected separately
(C2).

---------------------------------------------------------------------------------------------------------------------

## Part C: updates

### C1. Flashing the hub radio from the Pi (over USB)

- **Tool:** `esptool`, Espressif's official flasher. It is in the Raspberry Pi OS / Debian package `esptool`; it
  can also be installed with pip. Which one the Pi image uses is the image agent's choice. **Not checked on a Pi.**
- **Release files:**
  - `hub-radio-<version>.bin`: one merged image (bootloader + partitions + app) written at address 0.
  - `manifest.json`: `version`, `proto`, `sha256`, `chip:"esp32"`.
- **Steps (Pi):**
  1. Check the sha256.
  2. **Close the game's serial port.**
  3. Run:
     ```
     esptool --chip esp32 --port <radio port> --baud 460800 \
             --before default_reset --after hard_reset write_flash 0x0 hub-radio-<version>.bin
     ```
     `<radio port>` is the port the hub found the radio on (by its `hello` role), or as a fallback a
     `/dev/serial/by-id/usb-Silicon_Labs_CP2102<...>` port. (The binary is called `esptool.py` in older installs.)
     The CP2102 NodeMCU enters flash mode by itself through
     DTR/RTS, so no buttons are needed.
  4. Reopen the port and wait for `hello`. Check that `fw` equals the new version.
- **If flashing fails:** keep the old image file and flash it again. The ESP32 ROM bootloader can't be broken by a
  failed write, so the radio can always be flashed again.

### C2. Buzzer firmware update over Wi-Fi (messages and flow defined now, built later)

The Pi offers the firmware over HTTP on its hotspot. A buzzer can't receive Wi-Fi and listen to ESP-NOW on another
channel at the same time, so it leaves the game while it updates. **Only use this between shows.**

1. **Pi prepares:**
   - It puts `buzzer-<version>.bin` (app image only) and its signature on its web server, e.g.
     `http://<pi ip>/fw/buzzer-<version>.bin`.
   - **Recommended:** for the update, the Pi runs the hotspot with a **one-time random password**, or a separate
     update network. That way the password sent over the unencrypted radio is worthless afterwards. The image
     agent owns that part.
2. The Pi sends:
   ```
   {"cmd":"fw_update","id":N,"to":[3],"fw":"0.2.0","url":"http://192.168.4.1/fw/buzzer-0.2.0.bin",
    "size":912384,"sha256":"<64 hex>","sig":"<base64 ECDSA P-256 signature of the sha256>",
    "ssid":"<update ssid>","pass":"<one-time password>"}
   ```
   - **Limits:**
     - `fw`: at most 32 characters.
     - `url`: 8-200 characters.
     - `size`: up to 4 MB, and it must match the HTTP length.
     - `sha256`: 64 hex characters.
     - `sig`: base64 of the 64-byte raw signature `r||s` (32 + 32 bytes; not DER).
     - `ssid`: 1-32 characters.
     - `pass`: 0-64 characters.
     - `to`: as in A4.
   - The radio packs it into parts of up to 180 bytes (FW_UPDATE frames). The buzzer only acts once all parts have
     arrived, and there is one `delivery` for all parts.
   - Update a few buzzers at a time (suggested: 3).
   - **Key:** the buzzer uses the **same ECDSA P-256 key as the hub updates**.
     - Its public point is in `src/buzzer/fw_pubkey.h`. It is the same key as `code/hub/pi/keys/release-public.pem`.
     - The release workflow signs with `code/.github/scripts/sigtool.py sign-buzzer`: `openssl dgst -sha256 -sign`,
       converted from DER to the raw 64-byte `r||s`, then base64. That is exactly the `sig` above.
     - The buzzer checks that signature against the sha256 of the downloaded file.
     - The private key stays with the owner, outside the repo.
     - `no_key` only comes from a build made without a key.
     - The PC tests use a clearly fake signature only.
3. **Buzzer:**
   1. Checks the battery is at least 30 % (otherwise reports `failed` with `err:"low_battery"`).
   2. Reports `accepted`, then sets its dome to a slow blue pulse.
   3. Leaves ESP-NOW and joins the network.
   4. Downloads into the spare OTA slot, checking the size and sha256.
   5. **Checks the signature** with the public key built into the firmware (the release key, see above).
   6. Switches the boot slot and restarts.
4. **After the restart** the buzzer goes back to its saved ESP-NOW channel and reports `fw` with `done` and the new
   version.
   - A problem means it goes back with `failed` and an `err` code, and the old firmware keeps running. The codes:
     - `hash`, `sig`: wrong hash or signature;
     - `http`: download error;
     - `wifi`: no Wi-Fi within 30 s;
     - `low_battery`;
     - `no_key`;
     - `bad_request`;
     - `flash`.
   - If the new firmware doesn't hear its radio within 60 s, it asks the bootloader to go back to the old slot.
     Whether the Arduino bootloader supports that rollback is **not checked**.
   - The Pi sees all of this as `fw` events. `pct` is 0, or 100 for `done`; during the download the buzzer is
     silent.

---------------------------------------------------------------------------------------------------------------------

## Change log
- 1 (2026-12-11): first draft.
- 1 (2026-12-11, firmware built): no breaking change for the hub. Added:
  - A4.1: answers to the show agent's 3 questions.
  - `led` `fx:"auto"`.
  - `delivery` `acked_more` / `missing_more`.
  - `id` 0 is allowed.
  - `busy` limits.
  - round-0 `press_no` counted by the radio.
  - Part B in full detail: 12-byte header with `boot`, PONG 0x13, buzzer -> radio unicast.
  - fw_update limits and `sig` format.
- 1 (2026-12-11, handheld buzzer): **the LED layout changed (the hub must update)**.
  - The chain is now 0 dome (thumb button), 1 glow band, 2-5 A-D. It was 0 dome, 1-4 A-D.
  - A4.2 is the one table for the layout.
  - `led`/`arm` `i` also accepts names (`"dome"`, `"band"`, `"A"`-`"D"`). Using names keeps the hub independent of
    the numbers.
  - The band copies the main button unless set on its own.
  - `pair_req.leds` is 6.
  - Buttons and button names are unchanged.
