# Gettic's Game Show

Wireless game show buzzers for a LAN party stage: 10 battery-powered handheld buzzers with a big light-up
button and four A-D keys, a hub built on a Raspberry Pi 3 that runs the show on the big screen, a host page for
your phone, and a quiz editor.

It's open source, so you can build your own.

> **Status: v0.1.0, first public version.** The software, firmware and case designs are written and tested on a PC,
> but **nothing has run on real hardware yet**: no Pi, no ESP32 board, no printed case. Expect things to need fixing
> when they meet the real parts.

## Contents

- [What's in it](#whats-in-it)
- [Running a show](#running-a-show)
- [The big screen](#the-big-screen)
- [The host page](#the-host-page)
- [The quiz editor](#the-quiz-editor)
- [Making quizzes with AI (optional)](#making-quizzes-with-ai-optional)
- [The hub box](#the-hub-box)
- [Building the hardware](#building-the-hardware)
- [For developers](#for-developers)
- [License](#license)

## What's in it

| Part | Where | What it is |
|---|---|---|
| Hub software | `hub/` | The game server, show page, host page and quiz editor (Python 3, standard library only) |
| Pi setup | `hub/pi/` | Builds the hub box image for the Raspberry Pi 3 ([IMAGE.md](hub/pi/IMAGE.md)) |
| Firmware | `firmware/` | ESP32 code for the buzzers and the hub radio (PlatformIO, Arduino) |
| Cases | `hardware/` | 3D-printable cases in OpenSCAD: the hub box and the handheld buzzer |

## Running a show

1. Switch on the hub box. It makes its own Wi-Fi, `GameShow-XXXX`.
2. The box's small 2" screen shows the Wi-Fi password, the host password and the host page address
   (`http://192.168.4.1`). Both passwords are made at random on the first start.
3. Join the Wi-Fi with your phone and open the host page.
4. The big screen (HDMI) shows the lobby. Players press their buzzer to join, and you type their names.
5. Pick a quiz and run the show from your phone.

Every game rule is a setting per quiz, with a sensible default: points, penalties, countdowns, when buzzers open,
answer times, when the scoreboard shows, and more. You change them in the quiz editor.

### Question types

| Type | How players answer |
|---|---|
| Buzz-in | First to press the big button gets to answer |
| Multiple choice | Everyone picks A, B, C or D |
| True / false | Two of the A-D keys (A = true, B = false by default) |
| Picture / sound | Any of the above, with a picture or a short sound clip |

### Fair buzz-in

- Every press is sent until the hub confirms it, and is never counted twice.
- The hub radio stamps each press with its time since the round started, and the hub decides who was first.
- Once a winner is announced, it stays. If a press was made earlier but reached the hub late, it goes first in
  "next in line", and the host page marks it "pressed first, arrived late (X ms earlier)".

## The big screen

The show page is at `http://<box>/show/` and runs fullscreen on the box's HDMI output. Its look is
"Big prime-time show". All sounds are made by the project itself.

You can drive it with a keyboard or a presenter remote:

| Key | Does |
|---|---|
| Space, Enter, Page Down, Right arrow | Next step |
| R / W | Right / wrong |
| O | Open the buzzers |
| A | Reveal the answer |
| X | Skip |
| S | Scoreboard |
| L | Lobby |
| P, B or . | Pause / resume |
| M | Mute |

## The host page

Open `http://<box>/host/` on your phone (`http://<box>/` offers Host page, Quiz editor or Big screen). Log in with the host
password from the box's small screen.

- Choose a quiz, or resume a saved game.
- Name players as they press to join.
- Big Right / Wrong / Reveal / Skip buttons. Skip and New game need a second tap to confirm.
- A bottom bar with Pause, Mute and the next step.
- You see the answer and your notes. Sound questions get a "Play the sound again" button.
- Tap a player to change their points or name.
- A buzzers list with battery and signal, and a "blink" button to find a buzzer. Open or close pairing for new
  buzzers here too.
- Clear banners if the radio or the connection to the hub drops.
- The **Hub box** section shows the version and has the update button (see [Updates](#updates)).

## The quiz editor

Open `http://<box>/editor/` (host password). It saves by itself on the box.

You can also use it without the box: open `hub/web/editor/index.html` from a folder on a PC. Then it saves a .zip
that you import on the box.

- Make buzz-in, multiple choice A-D, picture/sound and true/false questions.
- Add pictures (big photos are shrunk for the Pi) and short sound clips.
- A settings page with every game rule.
- A live 16:9 preview that is the real show screen.
- Templates: "Mixed quiz night", "Kids' party quiz", "True or false quickfire".
- Spreadsheet import: CSV with `,` or `;`. Problems are listed per row. Download the template as .xlsx or .csv
  from the editor.
- Export and import quizzes as .zip.
- Deleted quizzes are moved to the `trash` folder in the hub's data folder, not lost.

## Making quizzes with AI (optional)

Everything works without AI. If you want help writing a quiz, "Make it with AI" in the quiz editor has two ways:

- **Copy and paste (any AI chat):** pick a topic, the number of questions and rounds, the language, the players
  (age and difficulty) and the kinds of questions. The editor writes an instruction to copy into any AI chat.
  Paste the answer back (or import it as .csv). It's checked like a spreadsheet import, with problems per row and
  a fix-up message to send back to the AI.
- **One step, with your own Anthropic API key:** save the key in the host page's "AI quiz maker" card. Then the
  editor makes a draft quiz directly.
  - The key is kept only on the box, never in quiz exports, and shown only as a short hint. You can remove it.
  - Use is billed to that Anthropic account.
  - It needs internet, through a LAN cable in the box.

The AI only writes text. Ideas for pictures and sounds go into the host notes.

## The hub box

The box runs from two images, both written with Raspberry Pi Imager: one for the SSD and a small start card
(micro SD). A spare start card is simply the same file written again.

- The system is read-only, so pulling the plug is safe.
- Quizzes and settings live on their own part of the SSD.
- The small screen also shows buzzer batteries and signal.
- If the Wi-Fi fails, plug in a LAN cable: the box is then `gameshow.local`, and its address is on the small screen.

**Ready-made images are not published yet.** The release build that makes them isn't in the repo yet.
[IMAGE.md](hub/pi/IMAGE.md) explains how the images are built and what's in them.

### Updates

- **Online:** "Check for updates" in the host page's Hub box section gets the newest release. It needs a LAN
  cable with internet.
- **USB stick:** put `gsb-hub-<version>.tar.gz` and its `.sig` file on a stick and plug it in.
- Only updates signed by the project are accepted. If a new version fails to start, the box goes back to the
  previous one by itself. Quizzes are never touched.
- When a release brings new hub radio firmware, the radio is updated too.

Buzzer updates over Wi-Fi are built into the firmware but switched off until the project has a signing key.

## Building the hardware

The cases are designs, **not printed yet**. Sizes marked `GUESS` in the files still need measuring against the
real parts. Each part prints flat without supports. Pick a part with the `part` setting in OpenSCAD, for example:

```
openscad -o shell.stl -D 'part="shell"' hub_case_compact.scad
```

### The buzzer

`hardware/buzzer/buzzer_case.scad`: a handheld oval grip, about 48 x 59 mm and 174 mm tall, held like a classic
quiz buzzer or a TV remote.

- A lit 30 mm thumb button on top, with a glowing band under it.
- Four lit 20 mm A-D keys down the front, in their answer colours: A orange, B cyan, C pink, D green.
- Inside: an ESP32 board with an 18650 battery holder.
- A battery hatch on the back, like a TV remote (one screw), so the battery comes out without opening the case.
- Micro-USB and the power switch at the bottom end. It stands on a flat base.
- Parts: 2 grip halves, battery hatch, top cap, glow band, bottom cap, key sled, 4 key caps.

The buzzer shows its battery level for 2 seconds when switched on. It sleeps after 10 minutes without the hub
(5 if it was never paired); press the big button to wake it. It finds the hub again by itself after a channel
change. Pins are in [PINS.md](firmware/PINS.md).

### The hub box

`hardware/hub/hub_case_compact.scad`: a compact box for a Raspberry Pi 3 Model B, a 2.5" SSD (under the Pi),
the ESP32 hub radio and a 2" screen on an angled front.

- Uses the Pi's own ports, with snap-shut hatches over the USB/LAN ports and the SD cards.
- Power: a USB-C socket with a rocker switch (default), or the Pi's own micro-USB (`power_mode`).
- Parts: shell, tray, lid, front panel, adapter bar, port hatch, SD hatch.

`hardware/hub/hub_case.scad` is the first, larger design. The compact case uses its helper parts, so keep both
files together.

### Firmware

The firmware is one PlatformIO project in `firmware/` with two builds:

```
pio run -e buzzer
pio run -e hub_radio
```

The hub radio is an ESP32 plugged into the Pi by USB. The radio and serial protocol is in
[PROTOCOL.md](firmware/PROTOCOL.md).

## For developers

### Try the hub on a PC

You need Python 3, nothing else. From `hub/`, in two terminals:

```
python tools/fake_radio.py --port 7777 --buzzers 4
python -m gsb_hub --data <a test folder> --radio tcp:127.0.0.1:7777 --dev
```

Then open `http://localhost:8080/`.

Start options of `python -m gsb_hub`:

| Option | Does |
|---|---|
| `--data <folder>` | Data folder for quizzes, settings and saves (needed) |
| `--radio` | `auto` (default), `serial:<port>`, `tcp:<host>:<port>` or `none` |
| `--port` | Web port (default 8080) |
| `--quiz <id>` | Load this quiz at start |
| `--resume` | Continue the saved game at start |
| `--host-url` | Host page address shown in the lobby |
| `--dev` | Dev mode (allows simulated presses) |
| `--set-password` | Set the host password and exit |

The host password is made on the first start and kept in `<data>/config/host.json`.

### Tests and checks

| What | Command | Run in |
|---|---|---|
| Hub tests | `python -m unittest discover -s tests` | `hub/` |
| Firmware tests (plain g++, no PlatformIO) | `sh test/run_native_tests.sh` | `firmware/` (on Windows via WSL) |
| Check quiz files | `python -m gsb_hub.quizcheck <quiz folder, quiz.json or .zip>` | `hub/` |

### Notes for changing things

- Game rules: every rule is one line in `hub/gsb_hub/settings.py`, with its default. The editor builds its
  settings page from that list.
- The show sounds are made by `hub/tools/make_sounds.py`.
- The host page and quiz editor have their own fixed black-and-red look for easy reading; the big screen uses the
  show theme (`hub/web/themes/primetime/`).

## License

- **Software** (`firmware/` and `hub/`): MIT, see [LICENSE-MIT](LICENSE-MIT).
- **Hardware designs, documentation and pictures**: CC BY-NC-SA 4.0 (non-commercial), see
  [LICENSE-CC-BY-NC-SA-4.0](LICENSE-CC-BY-NC-SA-4.0).
- **Fonts** (Oswald and Barlow, in `hub/web/themes/primetime/fonts/`): SIL Open Font License 1.1, with the
  license text next to each font.

The full split is in [LICENSE](LICENSE).
