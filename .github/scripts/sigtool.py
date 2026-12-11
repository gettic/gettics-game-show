"""Helpers for the release workflow (.github/workflows/release.yml). Python standard library + the openssl command.

  sigtool.py set-repo     <release.json> <owner/name>                the repo the box's online update uses
  sigtool.py hub-zip      <hub dir> <out.zip>                        hub software without tests and caches
  sigtool.py check-keys   <private.pem> <public.pem> <fw_pubkey.h>   both public keys belong to this private key
  sigtool.py sign-buzzer  <private.pem> <public.pem> <bin> <out.sig> base64 of raw r||s (64 bytes, PROTOCOL.md C2)

The private key is only read by openssl; nothing here prints it.
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile


def run(*args):
    return subprocess.run(args, capture_output=True, check=True).stdout


def point_from(der):
    """The 65-byte public point 04|X|Y from a P-256 SubjectPublicKeyInfo (DER, 91 bytes)."""
    if len(der) != 91 or der[-65] != 4:
        sys.exit("not an ECDSA P-256 public key")
    return der[-65:]


def set_repo(path, repo):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        sys.exit(f"bad repo name: {repo}")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["repo"] = repo
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1)
        f.write("\n")


def hub_zip(hub, out):
    skip_dirs = {"tests", "__pycache__", ".pytest_cache"}
    skip_ext = (".pyc", ".pyo", ".bak", ".tmp")
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(hub):
            dirs[:] = sorted(x for x in dirs if x not in skip_dirs and not x.startswith("."))
            for f in sorted(files):
                if f.endswith(skip_ext) or f.startswith("."):
                    continue
                p = os.path.join(d, f)
                z.write(p, "hub/" + os.path.relpath(p, hub).replace(os.sep, "/"))
                n += 1
    if n == 0:
        sys.exit("hub zip is empty")


def header_point(header):
    with open(header, encoding="utf-8") as f:
        txt = f.read()
    if not re.search(r"GSB_FW_PUBKEY_SET\s*=\s*true", txt):
        sys.exit(f"{header}: GSB_FW_PUBKEY_SET is not true (public key not filled in)")
    m = re.search(r"GSB_FW_PUBKEY\s*\[\s*65\s*\]\s*=\s*\{([^}]*)\}", txt)
    if not m:
        sys.exit(f"{header}: no GSB_FW_PUBKEY[65] = {{...}}")
    return bytes(int(h, 16) for h in re.findall(r"0x([0-9a-fA-F]{2})\b", m.group(1)))


def check_keys(priv, pub_pem, header):
    mine = point_from(run("openssl", "ec", "-in", priv, "-pubout", "-outform", "DER"))
    if point_from(run("openssl", "ec", "-pubin", "-in", pub_pem, "-outform", "DER")) != mine:
        sys.exit(f"{pub_pem} does not belong to the signing key")
    if header_point(header) != mine:
        sys.exit(f"{header} does not hold the signing key's public key")
    print("keys match")


def der_to_raw(der):
    """ECDSA-Sig-Value SEQUENCE { INTEGER r, INTEGER s } -> r||s, 32 + 32 bytes."""
    if der[0] != 0x30 or der[1] >= 0x80:
        sys.exit("unexpected signature format")
    i, out = 2, b""
    for _ in range(2):
        if der[i] != 0x02:
            sys.exit("unexpected signature format")
        n = der[i + 1]
        v = der[i + 2:i + 2 + n].lstrip(b"\0")
        if len(v) > 32:
            sys.exit("unexpected signature size")
        out += v.rjust(32, b"\0")
        i += 2 + n
    return out


def raw_to_der(raw):
    def integer(b):
        b = b.lstrip(b"\0") or b"\0"
        if b[0] & 0x80:
            b = b"\0" + b
        return b"\x02" + bytes([len(b)]) + b
    body = integer(raw[:32]) + integer(raw[32:])
    return b"\x30" + bytes([len(body)]) + body


def sign_buzzer(priv, pub_pem, path, out):
    raw = der_to_raw(run("openssl", "dgst", "-sha256", "-sign", priv, path))
    fd, tmp = tempfile.mkstemp()
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw_to_der(raw))        # round trip: what the buzzer checks must verify here too
        run("openssl", "dgst", "-sha256", "-verify", pub_pem, "-signature", tmp, path)
    finally:
        os.unlink(tmp)
    with open(out, "w", encoding="ascii", newline="\n") as f:
        f.write(base64.b64encode(raw).decode() + "\n")
    print(f"signed and verified: {out}")


COMMANDS = {"set-repo": set_repo, "hub-zip": hub_zip, "check-keys": check_keys, "sign-buzzer": sign_buzzer}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except subprocess.CalledProcessError as e:
        sys.exit(f"openssl failed: {' '.join(e.cmd[:3])} ... ({e.returncode}) {e.stderr.decode(errors='replace')[:300]}")
