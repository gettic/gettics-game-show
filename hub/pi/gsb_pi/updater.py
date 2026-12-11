"""Software updates: from the newest GitHub release (Update button on the host page) or a USB stick.

  python3 -m gsb_pi.updater online             newest release of the project on GitHub (needs internet: LAN cable)
  python3 -m gsb_pi.updater usb <device>        a USB stick (run by udev when a stick is plugged in)
  python3 -m gsb_pi.updater file <tar.gz>       a downloaded update file (its .sig must be next to it)

An update = gsb-hub-<version>.tar.gz + gsb-hub-<version>.tar.gz.sig (ECDSA P-256 / SHA-256, made by the release
workflow with the owner's private key; this box only has the public key). Steps:
  1. the signature must match the public key built into the image (otherwise: refused, nothing changes)
  2. unpacked next to the running version (only plain files, no paths outside the folder)
  3. a quick self-check (the code imports), then it becomes "current" and the old one "previous"
  4. the hub restarts; the launcher confirms the new version or goes back to the previous one by itself
  5. if the release brings new hub-radio firmware, the radio is flashed over USB (see radioflash.py)
Quizzes, pictures, settings and saved games are never touched: they live outside app/.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request

from . import launcher, paths
from .util import Runner, read_json, set_status, write_json

NAME = re.compile(r"^gsb-hub-(\d+\.\d+\.\d+)\.tar\.gz$")
MAX_TAR = 200 * 1024 * 1024
MAX_UNPACKED = 400 * 1024 * 1024
CONFIRM_S = 180


class UpdateError(Exception):
    pass


def parse_version(v) -> tuple | None:
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def running_version() -> str | None:
    return launcher.load_state()["current"] or _read_version(paths.factory())


def _read_version(folder: str) -> str | None:
    try:
        with open(os.path.join(folder, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


# ---------------------------------------------------------------- 1. signature
def verify_signature(path: str, sig: str, runner: Runner, pubkey: str | None = None) -> None:
    key = pubkey or paths.public_key()
    if not os.path.isfile(key):
        raise UpdateError("This hub can't check for updates. Use a USB update stick.")
    if not os.path.isfile(sig):
        raise UpdateError("This update file is damaged or not from Gettic's Game Show. Get a fresh one.")
    r = runner.run(["openssl", "dgst", "-sha256", "-verify", key, "-signature", sig, path], check=False)
    if r.returncode != 0 or "Verified OK" not in (r.stdout or ""):
        raise UpdateError("This update file is damaged or not from Gettic's Game Show. Get a fresh one.")


# ---------------------------------------------------------------- 2. unpacking
def safe_extract(tar_path: str, dest: str, top: str) -> None:
    """Unpack only regular files and folders under <top>/ into dest (no links, devices, absolute or ../ paths)."""
    total = 0
    with tarfile.open(tar_path, "r:gz") as tf:
        for m in tf.getmembers():
            name = m.name.replace("\\", "/")
            parts = name.split("/")
            if name.startswith("/") or ".." in parts or ":" in name:
                raise UpdateError(f"unsafe path in the update: {m.name}")
            if parts[0] != top:
                raise UpdateError(f"unexpected file in the update: {m.name}")
            if not (m.isfile() or m.isdir()):
                raise UpdateError(f"links and special files are not allowed: {m.name}")
            rel = parts[1:]
            if not rel or rel == [""]:
                continue
            target = os.path.join(dest, *rel)
            if m.isdir():
                os.makedirs(target, exist_ok=True)
                continue
            total += m.size
            if total > MAX_UNPACKED:
                raise UpdateError("the update is too large")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            src = tf.extractfile(m)
            with src, open(target, "wb") as out:
                left = m.size
                while True:
                    chunk = src.read(min(1 << 20, left + 1))
                    if not chunk:
                        break
                    left -= len(chunk)
                    if left < 0:
                        raise UpdateError("the update file is damaged")
                    out.write(chunk)
            os.chmod(target, 0o755 if m.mode & 0o111 else 0o644)


def self_check(folder: str, version: str, runner: Runner) -> None:
    if _read_version(folder) != version:
        raise UpdateError("This update file is damaged or not from Gettic's Game Show. Get a fresh one.")
    if not launcher.valid_release(folder):
        raise UpdateError("the update is incomplete")
    env_path = os.pathsep.join([folder, os.path.join(folder, "pi")])
    r = runner.run([sys.executable, "-c",
                    f"import sys; sys.path[:0] = {env_path.split(os.pathsep)!r}; import gsb_hub.web, gsb_hub.engine"],
                   check=False, timeout=60)
    if r.returncode != 0:
        raise UpdateError("The new version didn't start; the old one runs again.")


# ---------------------------------------------------------------- 3.-4. install, confirm or roll back
def install(tar_path: str, runner: Runner, force: bool = False, restart: bool = True,
            confirm_s: float = CONFIRM_S, sleep=time.sleep) -> dict:
    name = os.path.basename(tar_path)
    m = NAME.match(name)
    if not m:
        raise UpdateError(f"not an update file: {name}")
    version = m.group(1)
    set_status("verifying", f"Checking update {version}", version=version)
    verify_signature(tar_path, tar_path + ".sig", runner)
    now = running_version()
    if not force and parse_version(now) and parse_version(version) <= parse_version(now):
        set_status("done", f"Already up to date ({now})", version=now)
        return {"result": "up_to_date", "version": now}
    set_status("installing", f"Installing {version}", version=version)
    os.makedirs(paths.releases(), exist_ok=True)
    tmp = os.path.join(paths.releases(), f".new-{version}")
    final = os.path.join(paths.releases(), version)
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        safe_extract(tar_path, tmp, f"gsb-hub-{version}")
        self_check(tmp, version, runner)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    state = launcher.load_state()
    if state["current"] == version:            # re-installing the running version: keep its "previous"
        state["current"] = state["previous"]
    shutil.rmtree(final, ignore_errors=True)
    os.replace(tmp, final)
    prev = state["current"] if launcher.valid_release(launcher.release_dir(state["current"])) else None
    new = dict(state, current=version, previous=prev, pending=True, tries=0, failed=None, last_error=None)
    write_json(paths.state_file(), new)
    if not restart:
        return {"result": "installed", "version": version}
    set_status("restarting", f"Starting {version}", version=version)
    runner.run(["systemctl", "restart", "gsb-hub"])
    end = time.monotonic() + confirm_s
    while time.monotonic() < end:
        s = launcher.load_state()
        if s["current"] == version and not s["pending"]:
            cleanup(s)
            set_status("done", f"Updated to {version}", version=version)
            return {"result": "updated", "version": version, "folder": final}
        if s["current"] != version:
            set_status("failed", f"Version {version} did not start; went back to {s['current'] or 'factory'}",
                       version=s["current"])
            raise UpdateError(f"version {version} did not start; the previous version runs again")
        sleep(1.0)
    raise UpdateError(f"version {version} did not confirm in time")


def cleanup(state: dict) -> None:
    """Keep only the current and the previous version."""
    keep = {state.get("current"), state.get("previous")}
    for d in glob.glob(os.path.join(paths.releases(), "*")):
        if os.path.basename(d) not in keep:
            shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- sources: USB stick, GitHub
def find_update_files(folder: str) -> list[str]:
    """Update files on a stick (top level or a 'gameshow-update' folder), newest first."""
    found = []
    for d in (folder, os.path.join(folder, "gameshow-update")):
        for f in glob.glob(os.path.join(d, "gsb-hub-*.tar.gz")):
            m = NAME.match(os.path.basename(f))
            if m and os.path.isfile(f + ".sig"):
                found.append((parse_version(m.group(1)), f))
    return [f for _, f in sorted(found, reverse=True)]


def mounted_devices() -> set[str]:
    out = set()
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            for line in f:
                out.add(line.split()[0])
    except OSError:
        pass
    return out


def from_usb(device: str, runner: Runner) -> dict:
    dev = device if device.startswith("/dev/") else "/dev/" + device
    if not re.fullmatch(r"/dev/sd[a-z]\d*", dev):
        raise UpdateError(f"not a USB stick: {dev}")
    if dev in mounted_devices():
        return {"result": "ignored", "reason": "already in use (the system SSD?)"}
    r = runner.run(["blkid", "-o", "export", dev], check=False)
    info = dict(line.split("=", 1) for line in (r.stdout or "").splitlines() if "=" in line)
    if info.get("TYPE") not in ("vfat", "exfat", "ntfs", "ntfs3") or info.get("LABEL", "").startswith("GSB"):
        return {"result": "ignored", "reason": f"filesystem {info.get('TYPE')} / label {info.get('LABEL')}"}
    mnt = os.path.join(paths.run(), "usb")
    os.makedirs(mnt, exist_ok=True)
    runner.run(["mount", "-o", "ro,nosuid,nodev,noexec", dev, mnt])
    try:
        files = find_update_files(mnt)
        if not files:
            return {"result": "nothing", "reason": "no update files on the stick"}
        os.makedirs(paths.app(), exist_ok=True)
        work = tempfile.mkdtemp(prefix=".usb-", dir=paths.app())
        try:
            # copy first: the stick may be pulled out while we install
            src = files[0]
            dst = os.path.join(work, os.path.basename(src))
            shutil.copyfile(src, dst)
            shutil.copyfile(src + ".sig", dst + ".sig")
            return install(dst, runner)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    finally:
        runner.run(["umount", mnt], check=False)


def release_config() -> dict:
    return read_json(os.path.join(paths.factory(), "pi", "release.json"), {}) or {}


def pick_assets(release: dict, repo: str) -> tuple[str, str, str]:
    """(version, tar url, sig url) from a GitHub release; only download links of this project's releases."""
    prefix = f"https://github.com/{repo}/releases/download/"
    assets = {a.get("name"): a.get("browser_download_url", "") for a in release.get("assets") or []}
    tars = [(parse_version(NAME.match(n).group(1)), n) for n in assets if n and NAME.match(n) and n + ".sig" in assets]
    if not tars:
        raise UpdateError("the newest release has no update file for the hub")
    name = max(tars)[1]
    for u in (assets[name], assets[name + ".sig"]):
        if not u.startswith(prefix):
            raise UpdateError("download link is not this project's GitHub release: refused")
    return NAME.match(name).group(1), assets[name], assets[name + ".sig"]


def clock_ok() -> bool:
    return time.gmtime().tm_year >= 2025


def download(url: str, dest: str, limit: int) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "gsb-hub-updater", "Accept": "application/octet-stream"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            got += len(chunk)
            if got > limit:
                raise UpdateError("download too large")
            f.write(chunk)


def online(runner: Runner, fetch_json=None, fetch_file=download, wait_clock: float = 60) -> dict:
    repo = release_config().get("repo")
    if not repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise UpdateError("This hub can't check for updates. Use a USB update stick.")
    end = time.monotonic() + wait_clock
    while not clock_ok():                     # TLS needs the right date; the Pi has no clock battery
        if time.monotonic() > end:
            raise UpdateError("Can't reach the internet. Plug a LAN cable with internet into the hub.")
        time.sleep(2)
    set_status("checking", "Looking for a new version")
    api = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        rel = fetch_json(api) if fetch_json else json.load(urllib.request.urlopen(
            urllib.request.Request(api, headers={"User-Agent": "gsb-hub-updater",
                                                 "Accept": "application/vnd.github+json"}), timeout=30))
    except OSError as e:
        raise UpdateError("Can't reach the internet. Plug a LAN cable with internet into the hub.")
    version, tar_url, sig_url = pick_assets(rel, repo)
    now = running_version()
    if parse_version(now) and parse_version(version) <= parse_version(now):
        set_status("done", f"Already up to date ({now})", version=now)
        return {"result": "up_to_date", "version": now}
    os.makedirs(paths.app(), exist_ok=True)
    work = tempfile.mkdtemp(prefix=".dl-", dir=paths.app())
    try:
        set_status("downloading", f"Downloading {version}", version=version)
        tar = os.path.join(work, f"gsb-hub-{version}.tar.gz")
        fetch_file(sig_url, tar + ".sig", 16 * 1024)
        fetch_file(tar_url, tar, MAX_TAR)
        return install(tar, runner)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str]) -> int:
    runner = Runner()
    try:
        os.remove(paths.update_request())
    except OSError:
        pass
    try:
        if argv[:1] == ["online"]:
            res = online(runner)
        elif argv[:1] == ["usb"] and len(argv) == 2:
            res = from_usb(argv[1], runner)
        elif argv[:1] == ["file"] and len(argv) == 2:
            res = install(argv[1], runner, force="--force" in argv)
        else:
            print(__doc__)
            return 2
        if res.get("result") in ("updated", "installed"):
            from . import radioflash
            radioflash.after_update(os.path.join(paths.releases(), res["version"]), runner)
        print(json.dumps(res))
        return 0
    except (UpdateError, RuntimeError, OSError, tarfile.TarError) as e:
        set_status("failed", str(e))
        print(f"update failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
