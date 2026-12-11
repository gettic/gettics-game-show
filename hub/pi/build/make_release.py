"""Pack the hub software into an update file: gsb-hub-<version>.tar.gz (the same files go into the image).

  python3 pi/build/make_release.py --out DIR [--radio-bin hub-radio-X.bin --radio-manifest manifest.json]

Contents (top folder gsb-hub-<version>/): VERSION, gsb_hub/, web/, quiz-templates/, pi/ (gsb_pi, files, keys,
release.json) and optionally firmware/ (hub radio image + manifest, PROTOCOL.md C1). No tests, no tools, no caches.
Same input -> same bytes (fixed times and owners), so a rebuilt file can be compared.
Signing is a separate step in the release workflow (the private key never comes near this repo):
  openssl dgst -sha256 -sign <private.pem> -out gsb-hub-<v>.tar.gz.sig gsb-hub-<v>.tar.gz
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import re
import sys
import tarfile

HUB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # code/hub
INCLUDE = ("gsb_hub", "web", "quiz-templates", "pi")
SKIP_DIRS = {"__pycache__", "tests", "build", ".pytest_cache"}
SKIP_FILES = (".pyc", ".pyo", ".bak", ".tmp")
STAMP = 1767225600          # 2026-01-01, fixed file times


def version() -> str:
    with open(os.path.join(HUB, "gsb_hub", "__init__.py"), encoding="utf-8") as f:
        m = re.search(r'VERSION\s*=\s*"(\d+\.\d+\.\d+)"', f.read())
    if not m:
        raise SystemExit("no VERSION in gsb_hub/__init__.py")
    return m.group(1)


def files() -> list[tuple[str, str]]:
    """(path on disk, path inside the folder), sorted."""
    out = []
    for top in INCLUDE:
        for dirpath, dirnames, filenames in os.walk(os.path.join(HUB, top)):
            rel_dir = os.path.relpath(dirpath, HUB).replace(os.sep, "/")
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            if rel_dir == "pi/build" or rel_dir.startswith("pi/build/"):
                continue
            for fn in sorted(filenames):
                if fn.endswith(SKIP_FILES) or fn.startswith("."):
                    continue
                out.append((os.path.join(dirpath, fn), rel_dir + "/" + fn))
    return sorted(out, key=lambda x: x[1])


def _info(name: str, size: int, executable: bool) -> tarfile.TarInfo:
    ti = tarfile.TarInfo(name)
    ti.size, ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = size, STAMP, 0, 0, "root", "root"
    ti.mode = 0o755 if executable else 0o644
    return ti


EXECUTABLE = re.compile(r"(\.sh|/gsb-run)$")


def build(out_dir: str, radio_bin: str | None = None, radio_manifest: str | None = None,
          ver: str | None = None) -> str:
    ver = ver or version()
    top = f"gsb-hub-{ver}"
    entries: list[tuple[str, bytes, bool]] = [("VERSION", (ver + "\n").encode(), False)]
    for disk, rel in files():
        with open(disk, "rb") as f:
            data = f.read()
        if disk.endswith((".sh", ".service", ".path", ".rules", ".conf", ".txt")) or rel.endswith("gsb-run"):
            data = data.replace(b"\r\n", b"\n")          # a Windows checkout must not break shell scripts
        entries.append((rel, data, bool(EXECUTABLE.search(rel))))
    if radio_bin:
        with open(radio_manifest, encoding="utf-8") as f:
            man = json.load(f)
        man.setdefault("file", os.path.basename(radio_bin))
        with open(radio_bin, "rb") as f:
            entries.append(("firmware/" + man["file"], f.read(), False))
        entries.append(("firmware/manifest.json", json.dumps(man, indent=1).encode(), False))
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, top + ".tar.gz")
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
        dirs = sorted({"/".join(rel.split("/")[:i]) for rel, _, _ in entries for i in range(1, rel.count("/") + 1)})
        d = _info(top, 0, True)
        d.type = tarfile.DIRTYPE
        tf.addfile(d)
        for dn in dirs:
            d = _info(f"{top}/{dn}", 0, True)
            d.type = tarfile.DIRTYPE
            tf.addfile(d)
        for rel, data, exe in sorted(entries):
            tf.addfile(_info(f"{top}/{rel}", len(data), exe), io.BytesIO(data))
    with open(path, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=STAMP, compresslevel=9) as gz:
            gz.write(raw.getvalue())
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--radio-bin")
    ap.add_argument("--radio-manifest")
    a = ap.parse_args(argv)
    if bool(a.radio_bin) != bool(a.radio_manifest):
        ap.error("--radio-bin and --radio-manifest go together")
    print(build(a.out, a.radio_bin, a.radio_manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
