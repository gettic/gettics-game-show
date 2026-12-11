# Gettic's Game Show

> [!NOTE]
> **AI disclaimer:** This project, including its code, firmware, case designs and documentation, was made with the help of AI. It has been tested on a PC, but it may still contain mistakes.

Wireless game show buzzers for a LAN party stage: 10 battery-powered handheld buzzers with a big light-up
button and four A-D keys, a hub built on a Raspberry Pi 3 that runs the show on the big screen, a host page for
your phone, and a quiz editor.

It's open source, so you can build your own.

> **Status: v0.2.0.** The software, firmware and case designs are written and tested on a PC, but **nothing has run
> on real hardware yet**: no Pi, no ESP32 board, no printed case, and nobody has built one from the guides yet.
> Expect things to need fixing when they meet the real parts.

## Contents

- [What's in it](#whats-in-it)
- [Downloads: which file goes where](#downloads-which-file-goes-where)
- [Running a show](#running-a-show)
- [The big screen](#the-big-screen)
- [The host page](#the-host-page)
- [The quiz editor](#the-quiz-editor)
- [Making quizzes with AI (optional)](#making-quizzes-with-ai-optional)
- [The hub](#the-hub)
- [Privacy](#privacy)
- [Building the hardware](#building-the-hardware)
- [For developers](#for-developers)
- [License](#license)

## What's in it

| Part | Where | What it is |
|---|---|---|
| Hub software | `hub/` | The game server, show page, host page and quiz editor (Python 3, standard library only) |
| Pi setup | `hub/pi/` | Builds the hub image for the Raspberry Pi 3 ([IMAGE.md](hub/pi/IMAGE.md)) |
| Firmware | `firmware/` | ESP32 code for the buzzers and the hub radio (PlatformIO, Arduino) |
| Cases | `hardware/` | 3D-printable cases in OpenSCAD: the hub and the handheld buzzer |
| Build guides | `docs/` | Parts, printing, flashing, wiring and assembly, step by step ([start here](docs/README.md)) |

## Downloads: which file goes where

Each release on GitHub has these files. `<v>` is the version, for example `0.2.0`.

| File | Goes where |
|---|---|
| `gameshow-ssd-<v>.img.xz` | Onto the hub's SSD |
| `gameshow-startcard-<v>.img.xz` | Onto the hub's micro SD card |
| `buzzer-<v>-factory.bin` | A new buzzer board, flashed at address 0x0 |
| `hub-radio-<v>.bin` | The hub radio board, flashed at address 0x0 |
| `gsb-hub-<v>.tar.gz` + `.sig` | A hub update (USB stick or the update button) |
| `buzzer-<v>.bin` + `.sig` | A buzzer update over Wi-Fi (see [Updates](#updates)) |
| `cases-<v>.zip` | The STL files to print |
| `hub-<v>.zip` | The hub software, to try it on a PC |
| `SHA256SUMS.txt` | Checksums of all the files |

- Write both images with Raspberry Pi Imager ("Use custom"). Take both from the same release: they belong together.
- The `.bin` files are flashed from your browser. See the [flashing guide](docs/flashing.md).
- The release files are built and signed by GitHub Actions from this repository
  ([release.yml](.github/workflows/release.yml)).

## Running a show

1. Switch on the hub. It makes its own Wi-Fi, `GameShow-XXXX`.
2. The hub's small 2" screen shows the Wi-Fi password, the host password and the host page address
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

The show page is at `http://<hub>/show/` and runs fullscreen on the hub's HDMI output. All sounds are made by the
project itself.

There are eight looks. You pick one per quiz in the quiz editor (Settings, Show, Look):

| Look | Style |
|---|---|
| Big prime-time show (default) | The classic big TV quiz show |
| Modern studio | Graphite LED wall and glass panels |
| Neon arcade | Night grid with neon outlines |
| Christmas evening | Evergreen, gold and cranberry |
| Brutalist | Raw concrete, thick black borders, warning yellow |
| Northern lights | Night sky with an aurora and frosted cards |
| Blueprint | Cyanotype blue grid and technical lettering |
| Art Deco gala | Black and gold, sunbursts and stepped frames |

The A-D answer colours and shapes are the same in every look.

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

Open `http://<hub>/host/` on your phone (`http://<hub>/` offers Host page, Quiz editor or Big screen). Log in with the host
password from the hub's small screen.

- Choose a quiz, or resume a saved game. "Open quiz editor" takes you to the editor.
- Name players as they press to join.
- Big Right / Wrong / Reveal / Skip buttons. Skip and New game need a second tap to confirm.
- A bottom bar with Pause, Mute and the next step.
- You see the answer and your notes. Sound questions get a "Play the sound again" button.
- Tap a player to change their points or name.
- A buzzers list with battery and signal, and a "blink" button to find a buzzer. Open or close pairing for new
  buzzers here too.
- Clear banners if the radio or the connection to the hub drops.
- The **Hub** section shows the version and has the update button (see [Updates](#updates)).
- On the hub itself, the Hub section also has **Switch off** and **Restart**. Each needs a second tap.

### Switching the hub off

Tap Switch off, then tap again. Wait about 20 seconds, until the show screen is black and the hub's green light has
stopped blinking. Then unplug it. Quizzes and the game are saved.

## The quiz editor

Open `http://<hub>/editor/` (host password). It saves by itself on the hub.

You can also use it without the hub: open `hub/web/editor/index.html` from a folder on a PC. Then you download the
quiz as a .zip and import it on the hub.

- Make buzz-in, multiple choice A-D, picture/sound and true/false questions.
- Add pictures (big photos are shrunk for the Pi) and short sound clips.
- A settings page with every game rule.
- A live 16:9 preview that is the real show screen.
- Templates: "Mixed quiz night", "Kids' party quiz", "True or false quickfire".
- Spreadsheet import: CSV with `,` or `;`. Problems are listed per row. Download the template as .xlsx or .csv
  from the editor.
- Download and import quizzes as .zip.
- Pick the show's look per quiz (see [The big screen](#the-big-screen)).
- Deleted quizzes are moved to the `trash` folder in the hub's data folder, not lost.

## Making quizzes with AI (optional)

Everything works without AI. If you want help writing a quiz, "Make it with AI" in the quiz editor has two ways:

- **Copy and paste (any AI chat):** pick a topic, the number of questions and rounds, the language, the players
  (age and difficulty) and the kinds of questions. The editor writes an instruction to copy into any AI chat.
  Paste the answer back (or import it as .csv). It's checked like a spreadsheet import, with problems per row and
  a fix-up message to send back to the AI.
- **One step, with your own Anthropic API key:** save the key in the host page's "AI quiz maker" card. Then the
  editor makes a draft quiz directly.
  - The key is kept only on the hub, never in downloaded quizzes, and shown only as a short hint. You can remove it.
  - Use is billed to that Anthropic account.
  - It needs internet, through a LAN cable in the hub.

The AI only writes text. Ideas for pictures and sounds go into the host notes.

## The hub

The hub runs from two images, both in each release (see [Downloads](#downloads-which-file-goes-where)): one for the
SSD and a small start card (micro SD). A spare start card is simply the same file written again; the small screen
calls it the "spare SD card".

- The system is read-only, so pulling the plug is safe. Still, [switch it off](#switching-the-hub-off) first when
  you can.
- Quizzes and settings live on their own part of the SSD.
- The small screen also shows buzzer batteries and signal.
- If the Wi-Fi fails, plug in a LAN cable: the hub is then `gameshow.local`, and its address is on the small screen.

[IMAGE.md](hub/pi/IMAGE.md) explains how the images are built and what's in them. Until you have the images, the
[Pi setup by hand](docs/pi-setup-manual.md) guide is a draft way to set up the Pi yourself.

The images contain Raspberry Pi OS (Debian) software under its own licences. Its source code is available from the
Raspberry Pi and Debian source archives. This project's own code is in this repository.

### Updates

- **Online:** "Check for updates" in the host page's Hub section gets the newest release (tap twice). It needs a
  LAN cable with internet.
- **USB stick:** put `gsb-hub-<version>.tar.gz` and its `.sig` file on a stick and plug it in.
- Only updates signed by the project are accepted. If a new version fails to start, the hub goes back to the
  previous one by itself. Quizzes are never touched.
- When a release brings new hub radio firmware, the radio is updated too.
- One signing key signs the hub updates and the buzzer firmware. Its public half is in `hub/pi/keys/`.

The buzzer firmware can take signed updates over Wi-Fi, but the hub has no button to send them yet. Until then,
update a buzzer by flashing it from the browser (see the [flashing guide](docs/flashing.md)).

## Privacy

The hub has no accounts, no tracking, no ads and no analytics. Without a LAN cable, nothing leaves the hub: the
buzzers and phones use the hub's own Wi-Fi, which has no internet.

With a LAN cable that has internet, the hub contacts only these:

| What | When |
|---|---|
| GitHub (`api.github.com` and this project's release downloads) | Only when the host presses "Check for updates" |
| Anthropic (`api.anthropic.com`) | Only when the host has saved their own key and uses "Make it with AI" |
| An internet time server | To set the clock (the Pi has no clock battery, and updates need the right date) |

Nothing else. The show screen's browser runs with Google's background services switched off: no background
networking, component updates, sync, translate, safe-browsing checks, or crash and usage reports.

To keep it all offline: don't press the update button, don't save an AI key, or leave the LAN cable out.

## Building the hardware

**Start with the [build guides](docs/README.md).** They take you through it in order, for beginners:

| Guide | What you do |
|---|---|
| [Parts list](hardware/PARTS.md) | Buy the parts for 1 hub and as many buzzers as you want |
| [Printing](docs/printing.md) | Print the cases (PLA) |
| [Flashing](docs/flashing.md) | Put the firmware on each board, from your PC's browser |
| [Wiring](docs/wiring.md) | Which wire goes to which pin, with diagrams |
| [Build a buzzer](docs/build-buzzer.md) | Put a buzzer together, with pictures |
| [Build the hub](docs/build-hub.md) | Put the hub together, with pictures |
| [Pi setup by hand](docs/pi-setup-manual.md) | Only until you have the ready-made images (draft, not checked) |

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
- The two grip halves close with 4 M3 screws, and 2 short pieces of filament line them up as pins.
- Parts: 2 grip halves, battery hatch, top cap, glow band, bottom cap, key sled, 4 key caps.

The buzzer shows its battery level for 2 seconds when switched on. It sleeps after 10 minutes without the hub
(5 if it was never paired); press the big button to wake it. It finds the hub again by itself after a channel
change. Pins are in [PINS.md](firmware/PINS.md).

### The hub case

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
  show theme. Each theme has its own folder in `hub/web/themes/` (`primetime`, `studio`, `arcade`, `christmas`, `brutalist`, `aurora`, `blueprint`, `deco`).
- Release builds: [release.yml](.github/workflows/release.yml) runs the tests, builds and signs everything and makes
  a draft release when a `v*.*.*` tag is pushed. The signing key is kept only as a GitHub secret.

## License

- **Software** (`firmware/` and `hub/`): MIT, see [LICENSE-MIT](LICENSE-MIT).
- **Hardware designs, build guides (`docs/`) and pictures**: CC BY-NC-SA 4.0 (non-commercial), see
  [LICENSE-CC-BY-NC-SA-4.0](LICENSE-CC-BY-NC-SA-4.0).
- **Fonts** (Oswald, Barlow, Saira, Inter, Orbitron, Playfair Display, Archivo Black, IBM Plex Mono and Limelight, in each
  theme's `fonts/` folder): SIL Open Font License 1.1, with the license text next to each font.
- **Raspberry Pi OS** software in the hub images: its own licences (see [The hub](#the-hub)).

The full split is in [LICENSE](LICENSE).
