"""Run the fake hub radio by hand (PC only, no hardware):

  python tools/fake_radio.py --port 7777 --buzzers 4
  python -m gsb_hub --data <a TEST folder> --radio tcp:127.0.0.1:7777 --dev

Then type commands here:  pair 1 | press 1 [dome|A|B|C|D] | drop 1 | back 1 | restart | unplug | status | quit
(1 = the first fake buzzer). With --auto the buzzers press random buttons whenever a round is armed.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsb_hub.fakeradio import FakeRadio  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Fake hub radio (PROTOCOL.md part A over TCP)")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--buzzers", type=int, default=4)
    ap.add_argument("--auto", action="store_true", help="random presses whenever a round is armed")
    a = ap.parse_args()
    r = FakeRadio(port=a.port).start()
    macs = [f"24:6F:28:00:00:{i:02X}" for i in range(1, a.buzzers + 1)]
    for m in macs:
        r.add_buzzer(m)
    print(f"Fake radio on tcp:127.0.0.1:{r.port} with {len(macs)} unpaired buzzers. "
          f"Type 'pair N' for each (the hub must be in the lobby).", flush=True)

    def auto():
        while True:
            time.sleep(random.uniform(0.5, 2.5))
            with r.lock:
                armed = [b for b in r.buzzers.values() if b.bid and b.round and b.round not in r.locked]
            if armed:
                b = random.choice(armed)
                r.press(b.mac, random.choice(["dome", "A", "B", "C", "D"]))

    if a.auto:
        threading.Thread(target=auto, daemon=True).start()

    def mac(arg):
        return macs[int(arg) - 1]

    for line in sys.stdin:
        parts = line.split()
        if not parts:
            continue
        try:
            c = parts[0]
            if c == "quit":
                break
            elif c == "pair":
                r.request_pair(mac(parts[1]))
            elif c == "press":
                print(r.press(mac(parts[1]), parts[2] if len(parts) > 2 else "dome"), flush=True)
            elif c == "drop":
                r.drop(mac(parts[1]))
            elif c == "back":
                r.restore(mac(parts[1]))
            elif c == "restart":
                r.restart()
            elif c == "unplug":
                r.unplug()
            elif c == "status":
                r.status_all()
            else:
                print("unknown command", flush=True)
        except (IndexError, ValueError, KeyError) as e:
            print(f"error: {e}", flush=True)
    r.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
