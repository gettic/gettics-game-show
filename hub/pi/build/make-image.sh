#!/bin/bash
# Build the two image files a builder writes with Raspberry Pi Imager:
#   gameshow-ssd-<v>.img        the SSD: start copy (FAT) + system (ext4, read-only at run time) + data (ext4, grows)
#   gameshow-startcard-<v>.img  the micro SD start card: boot files only, never written by the box
#
#   sudo make-image.sh <raspios-lite-arm64.img.xz> <its sha256> <gsb-hub-X.Y.Z.tar.gz> <out dir> [country]
#
# Runs on a GitHub Actions ARM (arm64) Linux runner as root: the chroot runs natively, no emulation.
# Needs: xz-utils, parted/sfdisk, dosfstools, e2fsprogs, rsync, util-linux (losetup). See IMAGE.md.
set -euo pipefail

SRC=${1:?raspios image (.img.xz)}
SUM=${2:?sha256 of the raspios image}
TAR=${3:?gsb-hub release tar.gz}
OUT=${4:?output folder}
COUNTRY=${5:-DK}
HERE=$(cd "$(dirname "$0")" && pwd)
VER=$(basename "$TAR" .tar.gz | sed 's/^gsb-hub-//')
WORK=$(mktemp -d /var/tmp/gsb-image.XXXXXX)
mkdir -p "$OUT"
LOOPS=()
cleanup() {
  set +e
  for m in "$WORK/root/boot/firmware" "$WORK/root/dev/pts" "$WORK/root/dev" "$WORK/root/proc" "$WORK/root/sys" \
           "$WORK/root/run" "$WORK/root" "$WORK/new-boot" "$WORK/new-root" "$WORK/card"; do
    mountpoint -q "$m" && umount "$m"
  done
  for l in "${LOOPS[@]}"; do losetup -d "$l"; done
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "== check and unpack Raspberry Pi OS"
echo "$SUM  $SRC" | sha256sum -c -
xz -dc "$SRC" > "$WORK/base.img"
truncate -s +1536M "$WORK/base.img"                     # room for chromium and friends
LOOP=$(losetup -fP --show "$WORK/base.img"); LOOPS+=("$LOOP")
parted -s "$LOOP" resizepart 2 100%
e2fsck -fy "${LOOP}p2" || true
resize2fs "${LOOP}p2"

echo "== set it up (chroot)"
mkdir -p "$WORK/root"
mount "${LOOP}p2" "$WORK/root"
mount "${LOOP}p1" "$WORK/root/boot/firmware"
for d in dev dev/pts proc sys run; do mount --bind "/$d" "$WORK/root/$d"; done
# the build machine's DNS for apt inside the chroot; the image's own resolv.conf comes back afterwards
mv "$WORK/root/etc/resolv.conf" "$WORK/root/etc/resolv.conf.gsb-orig"
cp -L /etc/resolv.conf "$WORK/root/etc/resolv.conf"
DISKID=$(od -An -tx4 -N4 /dev/urandom | tr -d ' \n')
cp "$TAR" "$WORK/root/tmp/gsb.tar.gz"
cp "$HERE/setup.sh" "$WORK/root/tmp/gsb-setup.sh"
chroot "$WORK/root" /bin/bash /tmp/gsb-setup.sh /tmp/gsb.tar.gz "$DISKID" "$COUNTRY"
rm -f "$WORK/root/tmp/gsb.tar.gz" "$WORK/root/tmp/gsb-setup.sh"
rm -f "$WORK/root/etc/resolv.conf"
mv "$WORK/root/etc/resolv.conf.gsb-orig" "$WORK/root/etc/resolv.conf"
for d in run sys proc dev/pts dev; do umount "$WORK/root/$d"; done

echo "== the SSD image"
ROOT_MB=$(( $(du -sm --exclude=boot/firmware "$WORK/root" | cut -f1) * 13 / 10 + 512 ))
SSD="$OUT/gameshow-ssd-$VER.img"
truncate -s 0 "$SSD"; truncate -s $(( 4 + 512 + ROOT_MB + 256 + 4 ))M "$SSD"
sfdisk "$SSD" <<EOF
label: dos
label-id: 0x$DISKID
start=8192, size=1048576, type=c
size=$(( ROOT_MB * 2048 )), type=83
type=83
EOF
SL=$(losetup -fP --show "$SSD"); LOOPS+=("$SL")
mkfs.vfat -F 32 -n GSBSPARE "${SL}p1"          # not GSBSTART: only the SD card is mounted as /boot/firmware
mkfs.ext4 -q -L GSBROOT "${SL}p2"
mkfs.ext4 -q -L GSBDATA "${SL}p3"
mkdir -p "$WORK/new-boot" "$WORK/new-root"
mount "${SL}p1" "$WORK/new-boot"; mount "${SL}p2" "$WORK/new-root"
rsync -aHAX --exclude=/boot/firmware/* "$WORK/root/" "$WORK/new-root/"
rsync -rt "$WORK/root/boot/firmware/" "$WORK/new-boot/"            # a spare copy of the start files on the SSD
umount "$WORK/new-boot" "$WORK/new-root"

echo "== the start card image (boot files only)"
CARD="$OUT/gameshow-startcard-$VER.img"
truncate -s 0 "$CARD"; truncate -s 520M "$CARD"
sfdisk "$CARD" <<EOF
label: dos
label-id: 0x$(od -An -tx4 -N4 /dev/urandom | tr -d ' \n')
start=8192, type=c
EOF
CL=$(losetup -fP --show "$CARD"); LOOPS+=("$CL")
mkfs.vfat -F 32 -n GSBSTART "${CL}p1"
mkdir -p "$WORK/card"; mount "${CL}p1" "$WORK/card"
rsync -rt "$WORK/root/boot/firmware/" "$WORK/card/"
umount "$WORK/card"
umount "$WORK/root/boot/firmware" "$WORK/root"

echo "== compress"
xz -T0 -6 -f "$SSD"; xz -T0 -6 -f "$CARD"
( cd "$OUT" && sha256sum "gameshow-ssd-$VER.img.xz" "gameshow-startcard-$VER.img.xz" > "gameshow-$VER.sha256" )
echo "done: $OUT"
