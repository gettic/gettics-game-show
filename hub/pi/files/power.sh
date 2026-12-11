#!/bin/sh
# Switch the box off or restart it, asked for on the host page. Run as root by gsb-power.service when the hub
# (user gsb) drops /run/gsb/power-request. The file holds one word; anything else is ignored. The hub never gets sudo.
REQ=${GSB_RUN_DIR:-/run/gsb}/power-request
[ -f "$REQ" ] || exit 0
WORD=$(head -c 16 "$REQ" | tr -d ' \r\n')
rm -f "$REQ"
sync
case "$WORD" in
  poweroff) exec systemctl poweroff ;;
  reboot)   exec systemctl reboot ;;
  *)        echo "power request ignored: unknown word" >&2; exit 0 ;;
esac
