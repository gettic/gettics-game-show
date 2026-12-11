#!/bin/sh
# The show page fullscreen (run inside cage by gsb-kiosk.service). Waits up to 60 s for the hub first, so the
# browser never shows an error page at power-on. Sound may start by itself (autoplay), no first click needed.
i=0
while [ "$i" -lt 60 ]; do
  if curl -fsS -o /dev/null --max-time 2 http://127.0.0.1/api/health; then break; fi
  i=$((i + 1))
  sleep 1
done

BROWSER=$(command -v chromium-browser || command -v chromium)
PROFILE="${XDG_RUNTIME_DIR:-/run/gsb}/chromium"   # in memory: the system disk is read-only

exec "$BROWSER" \
  --kiosk --app=http://127.0.0.1/show/ \
  --ozone-platform=wayland \
  --autoplay-policy=no-user-gesture-required \
  --noerrdialogs --disable-infobars --no-first-run --no-default-browser-check \
  --disable-features=Translate,MediaRouter,OptimizationHints \
  --disable-pinch --overscroll-history-navigation=0 \
  --check-for-update-interval=31536000 --disable-component-update \
  --password-store=basic \
  --user-data-dir="$PROFILE" --disk-cache-size=33554432
