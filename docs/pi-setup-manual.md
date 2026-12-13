# Pi setup by hand (the simpler alternative to the SSD image)

> **Not run on a real Pi yet.** These steps follow `code/hub/pi/build/setup.sh` (the script that builds the image)
> without the SSD-only parts. They were checked against the hub software, not on hardware.

The ready-made image puts the system on the SSD and makes it read-only, so it's safe to pull the plug. This hand
setup is simpler: **everything is on one microSD card, and the system is normal and writable.** The hub software
works the same way on it:
- the first start makes the data folders in `/srv/gsb-data`;
- updates install into `/srv/gsb-data/app`.

The SSD is not used until you switch to the image (`gameshow-ssd-<version>.img.xz`, from the release).

**Switching off:** on the host page, go to **Hub** and tap **Switch off** (it asks twice). Wait about 20 s, until the
screen is black and the green light has stopped blinking, then unplug. Pulling the power without this can damage the
card.

**You need:** the built hub, a microSD card (16 GB or more), a PC with Raspberry Pi Imager
(https://www.raspberrypi.com/software/), a USB keyboard, an HDMI screen, and a **LAN cable** with internet for the
setup.

## Step 1: write Raspberry Pi OS

1. In Raspberry Pi Imager, choose:
   - device: **Raspberry Pi 3**;
   - operating system: **Raspberry Pi OS (other) > Raspberry Pi OS Lite (64-bit)** (Bookworm or newer);
   - storage: your microSD card.
2. When it asks to apply OS customisation, choose **Edit settings**:
   - set a user name and password, your keyboard layout, and the Wi-Fi **country**;
   - leave the Wi-Fi network empty.

   Save, then click **Yes** to write.
3. Put the card into the Pi. Connect the keyboard, the screen and the LAN cable, and switch the hub on.
4. Log in with your user.

## Step 2: update and install the packages

Type each line and press Enter (it takes a while):

```
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y --no-install-recommends python3 python3-pil python3-spidev python3-lgpio fonts-dejavu-core cage seatd curl openssl ca-certificates network-manager dnsmasq-base avahi-daemon rfkill esptool unzip
sudo apt install -y --no-install-recommends chromium || sudo apt install -y --no-install-recommends chromium-browser
```

## Step 3: the hub software

Use the newest release. In the commands, replace `<v>` with its number, for example `0.2.0`.

**If the release has a `gsb-hub-<v>.tar.gz` file** (use this one when it's there):

```
cd ~
curl -LO https://github.com/gettic/gettics-game-show/releases/download/v<v>/gsb-hub-<v>.tar.gz
sudo mkdir -p /opt/gsb/factory
sudo tar -xzf gsb-hub-<v>.tar.gz -C /opt/gsb/factory --strip-components=1 --no-same-owner
```

**If it only has `hub-<v>.zip`** (v0.1.0):

```
cd ~
curl -LO https://github.com/gettic/gettics-game-show/releases/download/v<v>/hub-<v>.zip
unzip hub-<v>.zip -d gsb-hub
sudo mkdir -p /opt/gsb/factory
sudo cp -r gsb-hub/hub/. /opt/gsb/factory/
echo <v> | sudo tee /opt/gsb/factory/VERSION
```

**Then, after either one:**

```
sudo chmod 755 /opt/gsb/factory/pi/files/*.sh /opt/gsb/factory/pi/files/gsb-run
sudo python3 -m compileall -q /opt/gsb/factory
```

## Step 4: the hub's user and services

```
sudo useradd --system --create-home --home-dir /home/gsb --shell /usr/sbin/nologin gsb
for g in video render input audio spi gpio dialout plugdev netdev; do getent group $g >/dev/null && sudo usermod -aG $g gsb; done
F=/opt/gsb/factory/pi/files
sudo install -m 644 $F/systemd/* /etc/systemd/system/
sudo install -m 644 $F/90-gsb-usb-update.rules /etc/udev/rules.d/
sudo install -m 644 $F/gsb-tmpfiles.conf /usr/lib/tmpfiles.d/gsb.conf
sudo mkdir -p /etc/NetworkManager/dnsmasq-shared.d /srv/gsb-data
sudo install -m 644 $F/dnsmasq-shared-gsb.conf /etc/NetworkManager/dnsmasq-shared.d/gsb.conf
sudo systemctl enable gsb-firstboot.service gsb-network.service gsb-hub.service gsb-screen.service gsb-kiosk.service gsb-update-request.path gsb-power-request.path NetworkManager.service avahi-daemon.service
sudo systemctl disable getty@tty1.service
sudo systemctl set-default multi-user.target
```

What the last lines do:
- `disable getty@tty1` removes the login prompt from the HDMI screen, so the show page can use the screen. You can
  still log in on the second console with **Ctrl+Alt+F2**.
- `set-default multi-user.target` makes sure no desktop starts. It matters if you wrote the Desktop version by
  mistake.

## Step 5: name, journal and boot settings

```
echo gameshow | sudo tee /etc/hostname
sudo sed -i 's/^127\.0\.1\.1.*/127.0.1.1\tgameshow/' /etc/hosts
sudo mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=32M\n' | sudo tee /etc/systemd/journald.conf.d/gsb.conf
cat /opt/gsb/factory/pi/files/boot/config-gsb.txt | sudo tee -a /boot/firmware/config.txt
```

The journal lines keep the system log in memory only, which saves wear on the card.

Next, open the boot command line:

```
sudo nano /boot/firmware/cmdline.txt
```

Add the words below to the end of its **one line**. Use your own country code instead of `DK`, and keep it all on
one line. Save with Ctrl+O, Enter, then close with Ctrl+X.

```
video=HDMI-A-1:1920x1080@60 cfg80211.ieee80211_regdom=DK
```

**Leave out** these parts of `setup.sh`; they are for the SSD image only:
- the `fstab` lines;
- `overlayroot` and `update-initramfs`;
- the `root=PARTUUID=...` and `overlayroot` words on the command line;
- the packages `overlayroot`, `cloud-guest-utils` and `e2fsprogs`.

Optional, like the image:

```
sudo systemctl mask apt-daily.timer apt-daily-upgrade.timer
sudo passwd -l root
```

- The first line stops the system from updating itself in the background.
- The second locks the root account.

## Step 6: SSH off and start

Switch SSH off, like the image does. Otherwise every guest on the hub's Wi-Fi could reach it:

```
sudo systemctl disable --now ssh
sudo reboot
```

You can switch SSH back on later from the keyboard console (Ctrl+Alt+F2): `sudo systemctl enable --now ssh`.

After the restart:
- the HDMI screen shows the show page;
- the 2" screen shows the hub's Wi-Fi name and passwords, which are made on this first start.

Connect a phone or laptop to that Wi-Fi and open **http://192.168.4.1** for the host page.

## Switching to the SSD image later

1. Save your quizzes first. Open the quiz editor with the **Open quiz editor** button on the host page. Use
   **Download .zip** on each quiz.
2. Write the SSD image (`gameshow-ssd-<version>.img.xz`) and the start card (`gameshow-startcard-<version>.img.xz`)
   from the release (Raspberry Pi Imager, "Use custom").
3. Bring the quizzes back with **Import a quiz .zip** in the quiz editor.
