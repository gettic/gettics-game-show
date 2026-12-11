#!/bin/bash
# Turn a Raspberry Pi OS Lite (64-bit) system into the game show hub. Runs INSIDE the image (chroot, as root) on
# the build machine (GitHub Actions ARM runner, see IMAGE.md). Never run it on a PC or on a Pi in use.
#
#   setup.sh <release.tar.gz> <ssd disk id, 8 hex> [wifi country, default DK]
#
# The software is unpacked to /opt/gsb/factory (read-only at run time; updates go to the data part instead).
set -euo pipefail

TAR=${1:?usage: setup.sh <gsb-hub-X.Y.Z.tar.gz> <ssd disk id> [wifi country]}
DISKID=${2:?ssd disk id (8 hex digits) missing}
COUNTRY=${3:-DK}
[[ $DISKID =~ ^[0-9a-f]{8}$ ]] || { echo "bad disk id: $DISKID" >&2; exit 1; }
[[ $COUNTRY =~ ^[A-Z]{2}$ ]] || { echo "bad country: $COUNTRY" >&2; exit 1; }
FACTORY=/opt/gsb/factory
FILES=$FACTORY/pi/files
BOOT=/boot/firmware
export DEBIAN_FRONTEND=noninteractive

echo "== packages"
apt-get update
apt-get install -y --no-install-recommends \
  python3 python3-pil python3-spidev python3-lgpio fonts-dejavu-core \
  cage seatd curl openssl ca-certificates \
  network-manager dnsmasq-base avahi-daemon rfkill \
  overlayroot cloud-guest-utils e2fsprogs \
  esptool
apt-get install -y --no-install-recommends chromium || apt-get install -y --no-install-recommends chromium-browser
apt-get purge -y dphys-swapfile || true          # no swap file on a read-only system
apt-get clean
rm -rf /var/lib/apt/lists/*

echo "== the software"
rm -rf "$FACTORY"
mkdir -p "$FACTORY"
tar -xzf "$TAR" -C "$FACTORY" --strip-components=1 --no-same-owner
chmod 755 "$FILES"/*.sh "$FILES"/gsb-run
python3 -m compileall -q "$FACTORY" || true         # compiled once here: the system is read-only later

echo "== user"
id gsb >/dev/null 2>&1 || useradd --system --create-home --home-dir /home/gsb --shell /usr/sbin/nologin gsb
for g in video render input audio spi gpio dialout plugdev netdev; do
  getent group "$g" >/dev/null && usermod -aG "$g" gsb
done
passwd -l root
# no login wizard and no SSH: the box is an appliance (a LAN cable + the host page is the way in)
systemctl disable userconfig.service 2>/dev/null || true
systemctl mask userconfig.service 2>/dev/null || true
systemctl disable ssh.service 2>/dev/null || true
rm -f "$BOOT/userconf.txt" "$BOOT/ssh"

echo "== services"
install -m 644 "$FILES"/systemd/* /etc/systemd/system/
install -m 644 "$FILES/90-gsb-usb-update.rules" /etc/udev/rules.d/
install -m 644 "$FILES/gsb-tmpfiles.conf" /usr/lib/tmpfiles.d/gsb.conf
mkdir -p /etc/NetworkManager/dnsmasq-shared.d
install -m 644 "$FILES/dnsmasq-shared-gsb.conf" /etc/NetworkManager/dnsmasq-shared.d/gsb.conf
systemctl enable gsb-firstboot.service gsb-network.service gsb-hub.service gsb-screen.service \
  gsb-kiosk.service gsb-update-request.path gsb-power-request.path NetworkManager.service avahi-daemon.service
systemctl disable getty@tty1.service
systemctl set-default multi-user.target
# nothing that writes or updates by itself
systemctl mask apt-daily.timer apt-daily-upgrade.timer man-db.timer e2scrub_all.timer 2>/dev/null || true

echo "== name and journal"
echo gameshow > /etc/hostname
sed -i 's/^127\.0\.1\.1.*/127.0.1.1\tgameshow/' /etc/hosts
grep -q gameshow /etc/hosts || echo -e "127.0.1.1\tgameshow" >> /etc/hosts
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=32M\n' > /etc/systemd/journald.conf.d/gsb.conf

echo "== disks"
mkdir -p /srv/gsb-data
cat > /etc/fstab <<EOF
PARTUUID=$DISKID-02  /               ext4  defaults,noatime               0 1
LABEL=GSBDATA        /srv/gsb-data   ext4  defaults,noatime,commit=5      0 2
LABEL=GSBSTART       $BOOT  vfat  ro,defaults,nofail       0 0
EOF
# read-only system: overlayroot keeps changes in memory (gone at restart); the data part is not covered
echo 'overlayroot="tmpfs:recurse=0"' > /etc/overlayroot.local.conf

echo "== boot files (the start card)"
sed -e "s/@SSD_ID@/$DISKID/" -e "s/@WIFI_COUNTRY@/$COUNTRY/" "$FILES/boot/cmdline-template.txt" > "$BOOT/cmdline.txt"
grep -q "Gettic's Game Show" "$BOOT/config.txt" || cat "$FILES/boot/config-gsb.txt" >> "$BOOT/config.txt"
update-initramfs -u -k all

echo "== done: $(cat "$FACTORY/VERSION")"
