#!/bin/sh
# First start only: make the data part (quizzes, pictures, settings) fill the rest of the SSD.
# It is the last partition on the SSD, so it can grow; ext4 grows while mounted. Never fatal.
SRC=$(findmnt -no SOURCE /srv/gsb-data) || exit 0
DISK=/dev/$(lsblk -no PKNAME "$SRC") || exit 0
NUM=$(cat "/sys/class/block/$(basename "$SRC")/partition" 2>/dev/null) || exit 0
growpart "$DISK" "$NUM" || true          # "NOCHANGE" when it is already full size
resize2fs "$SRC" || true
exit 0
