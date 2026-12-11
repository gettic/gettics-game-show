# The hub box image (Raspberry Pi 3)

How the ready-made image is built and what's in it. The build runs on a **GitHub Actions ARM (arm64) Linux runner**
(the release workflow, made separately), never on a developer PC.

## What the builder gets

Two files per release, both written with Raspberry Pi Imager ("Use custom"):

| File | Goes on | What it holds |
|---|---|---|
| `gameshow-ssd-<v>.img.xz` | the SSD (USB) | `GSBSPARE` start files (spare copy, FAT) · `GSBROOT` system (ext4) · `GSBDATA` quizzes/settings (ext4, grows to fill the SSD at first start) |
| `gameshow-startcard-<v>.img.xz` | the micro SD card | `GSBSTART`: the boot files only. The box never writes to it, so the spare card is simply the same file written twice. |

The Pi 3 starts from the SD card, which hands over to the system on the SSD (`root=PARTUUID=<ssd id>-02`).
An SSD and a start card belong together: both come from the same build (same SSD id).

## How it runs

- **Read-only system:** `overlayroot` (tmpfs) puts every change to the system in memory, so pulling the plug is safe.
  Only `/srv/gsb-data` (the `GSBDATA` part) is written: `quizzes/`, `config/` (host password, Wi-Fi name and
  password), `saves/`, `trash/`, `app/` (installed updates). The SD card is mounted read-only.
- **Services** (`pi/files/systemd/`):
  - `gsb-firstboot`: first start only. Grows the data part, makes the folders, and creates a random Wi-Fi name and password.
  - `gsb-network`: the hotspot (NetworkManager, `192.168.4.1`), made again at every start.
  - `gsb-hub`: the launcher starts the current version. If a new version fails, it goes back to the previous one.
  - `gsb-kiosk`: `cage` + Chromium fullscreen on HDMI at 1080p, with `--autoplay-policy=no-user-gesture-required`.
  - `gsb-screen`: the 2" status screen.
  - `gsb-update-request.path` / `gsb-update-online`: the host page's update button.
  - `gsb-power-request.path` / `gsb-power` (`files/power.sh`): the host page's "Switch off" and "Restart" buttons (the hub drops `/run/gsb/power-request` with one word; root runs `systemctl poweroff` or `reboot`).
  - `gsb-usb-update@`: starts when a USB stick is plugged in.
- **The host password** is made by the hub on its first start (`config/host.json`). Both passwords are shown on the
  2" screen. No password is in the image or the repo.
- **Network:**
  - The box's own Wi-Fi is `GameShow-XXXX`. The host page is at `http://192.168.4.1` (also `gameshow.lan`).
  - The LAN cable is the backup: it gets its address by DHCP, and the box is then `gameshow.local`. The address is also on the 2" screen.
- **No SSH, no login prompt, root locked.** The box is an appliance.

## Updates (software only)

- **The update file:** `gsb-hub-<v>.tar.gz` + `.sig`, made by `pi/build/make_release.py`. The workflow signs it with
  the owner's private key (`openssl dgst -sha256 -sign`). The box checks it against `pi/keys/release-public.pem`.
- **Where updates come from:** the host page's button (the newest GitHub release of the repo in `pi/release.json`;
  needs a LAN cable with internet), or a USB stick with the two files at the top level or in `gameshow-update/`.
- **Installing:** the new version is unpacked next to the old one and must start and answer within 90 s, or the box
  goes back to the previous version by itself. Quizzes are never touched.
- **Hub radio:** if the release has `firmware/manifest.json` + `hub-radio-<v>.bin`, the radio is flashed with esptool
  (PROTOCOL.md C1), and the previous image is written back if that fails.
- **Buzzer updates:** `python3 -m gsb_pi.network update-net on` switches the hotspot to a one-time random password
  for PROTOCOL.md C2 (`off` switches back).

## Build steps (for the workflow)

1. **Packages on the runner:** `xz-utils parted fdisk dosfstools e2fsprogs rsync`.
2. **The update file:**
   - `python3 code/hub/pi/build/make_release.py --out dist [--radio-bin ... --radio-manifest ...]`
   - then sign it: `openssl dgst -sha256 -sign "$KEY" -out dist/gsb-hub-<v>.tar.gz.sig dist/gsb-hub-<v>.tar.gz`
   - Before packing, put the public key in `code/hub/pi/keys/release-public.pem` and the repo name in `pi/release.json`.
3. **Raspberry Pi OS Lite arm64:** download it from the official site (Bookworm or newer) and note its sha256.
4. **The images:** `sudo code/hub/pi/build/make-image.sh raspios.img.xz <sha256> dist/gsb-hub-<v>.tar.gz out DK`
   - The last value is the Wi-Fi country; the hotspot needs one.
   - The script checks the download, adds room, runs `setup.sh` inside the image (native arm64 chroot), and writes the two images plus a `.sha256`.
5. **Release assets:** the two `.img.xz` files, `gsb-hub-<v>.tar.gz` + `.sig`, and the `.sha256`.

## Not checked yet

Nothing here has run on a real Pi or a build runner. That includes the overlayroot initramfs, cage/Chromium on the
Pi 3, NetworkManager AP mode, the ST7789 init, esptool flashing and the boot time. The parts checked on a PC are the
Python parts (unit tests), shell syntax and the 2" screen previews.
