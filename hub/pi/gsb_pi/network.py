"""First boot and the Wi-Fi hotspot (NetworkManager).

  python3 -m gsb_pi.network firstboot     once: make the data folders, hotspot name + password (random)
  python3 -m gsb_pi.network hotspot       every boot: (re)create the hotspot from config/hotspot.json
  python3 -m gsb_pi.network update-net on|off
                                          buzzer firmware updates: switch the hotspot to a one-time random
                                          password (PROTOCOL.md C2), then back. The host's phone drops off
                                          meanwhile, so it is only for between shows.

The system disk is read-only (changes vanish at restart), so the hotspot is created again at every boot from the
settings kept on the data part. The host password itself is made by the hub on its first start (config/host.json).
"""
from __future__ import annotations

import os
import sys

from . import paths
from .util import Runner, random_text, read_json, write_json

CON = "gsb-hotspot"
ADDRESS = "192.168.4.1"
HOTSPOT_FILE = "hotspot.json"


def hotspot_path() -> str:
    return os.path.join(paths.config(), HOTSPOT_FILE)


def firstboot(uid: int | None = None, gid: int | None = None) -> dict:
    """Make the data folders and the hotspot settings if they don't exist yet. Safe to run again."""
    for sub in ("quizzes", "config", "saves", "trash", "app/releases"):
        os.makedirs(os.path.join(paths.data(), sub), exist_ok=True)
    cfg = read_json(hotspot_path())
    if not cfg or not cfg.get("ssid") or len(cfg.get("password") or "") < 8:
        cfg = {"ssid": "GameShow-" + random_text(4, "ABCDEFGHJKMNPQRSTUVWXYZ23456789"),
               "password": random_text(4) + "-" + random_text(4) + "-" + random_text(4),
               "channel": 0}
        write_json(hotspot_path(), cfg, mode=0o600)
    if uid is not None:
        for dirpath, dirnames, filenames in os.walk(paths.data()):
            for n in [dirpath] + [os.path.join(dirpath, f) for f in filenames]:
                try:
                    os.chown(n, uid, gid if gid is not None else -1)
                except OSError:
                    pass
    return cfg


def hotspot_commands(ssid: str, password: str, channel: int = 0) -> list[list[str]]:
    """nmcli commands for the hotspot: 2.4 GHz access point at 192.168.4.1, the Pi hands out addresses (shared)."""
    add = ["nmcli", "connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", CON, "autoconnect", "yes",
           "ssid", ssid, "802-11-wireless.mode", "ap", "802-11-wireless.band", "bg",
           "ipv4.method", "shared", "ipv4.addresses", ADDRESS + "/24", "ipv6.method", "disabled",
           "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password,
           "wifi-sec.proto", "rsn", "wifi-sec.pairwise", "ccmp", "wifi-sec.group", "ccmp",
           "802-11-wireless.powersave", "2", "connection.autoconnect-priority", "100"]
    if channel:
        add += ["802-11-wireless.channel", str(int(channel))]
    return [["nmcli", "connection", "delete", CON], add, ["nmcli", "connection", "up", CON]]


def start_hotspot(runner: Runner | None = None, password: str | None = None) -> dict:
    runner = runner or Runner()
    cfg = read_json(hotspot_path()) or firstboot()
    cmds = hotspot_commands(cfg["ssid"], password or cfg["password"], int(cfg.get("channel") or 0))
    runner.run(cmds[0], check=False)            # not there yet after a restart: fine
    runner.run(cmds[1])
    runner.run(cmds[2], timeout=60)
    return cfg


def update_network(on: bool, runner: Runner | None = None) -> str | None:
    """Buzzer updates: a one-time hotspot password (sent to the buzzers over the radio, worthless afterwards)."""
    runner = runner or Runner()
    run_file = os.path.join(paths.run(), "update-net.json")
    if on:
        once = random_text(16)
        start_hotspot(runner, password=once)
        write_json(run_file, {"ssid": (read_json(hotspot_path()) or {}).get("ssid"), "password": once}, mode=0o640)
        try:                                      # the hub (group gsb) reads it to send it in fw_update
            import grp
            os.chown(run_file, -1, grp.getgrnam("gsb").gr_gid)
        except (ImportError, KeyError, OSError):
            pass
        return once
    start_hotspot(runner)
    try:
        os.remove(run_file)
    except OSError:
        pass
    return None


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "firstboot":
        import pwd
        try:
            u = pwd.getpwnam("gsb")
            firstboot(u.pw_uid, u.pw_gid)
        except KeyError:
            firstboot()
        return 0
    if cmd == "hotspot":
        cfg = start_hotspot()
        print(f"hotspot {cfg['ssid']} up at {ADDRESS}")
        return 0
    if cmd == "update-net" and len(argv) == 2 and argv[1] in ("on", "off"):
        update_network(argv[1] == "on")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
