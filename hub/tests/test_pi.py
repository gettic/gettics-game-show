"""The Pi side (code/hub/pi): first boot + hotspot, launcher rollback, updater checks, radio flashing, 2" screen,
release packing, unit files. Everything runs in temp folders with fake commands: no network, no hardware, no root.
Real signature checks use openssl with a throwaway key made in the test (skipped where openssl is missing)."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest

from helpers import TempDir

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "pi"))
sys.path.insert(0, os.path.join(HUB, "pi", "build"))

from gsb_pi import launcher, network, paths, radioflash, updater  # noqa: E402
from gsb_pi.screen import layout, render  # noqa: E402
from gsb_pi.screen.st7789 import ST7789  # noqa: E402
import make_release  # noqa: E402

OPENSSL = shutil.which("openssl")


class FakeRunner:
    """Records commands. openssl verify: OK when the .sig holds b"GOOD:" + sha256 of the file (or real openssl
    if real_openssl). Python self-checks really run. Hooks per command name can change things (e.g. systemctl)."""

    def __init__(self, real_openssl=False):
        self.calls = []
        self.hooks = {}
        self.real_openssl = real_openssl

    def run(self, args, timeout=120, check=True):
        self.calls.append(list(args))
        name = os.path.basename(args[0])
        if name in self.hooks:
            rc, out = self.hooks[name](args)
        elif args[0] == sys.executable or (name == "openssl" and self.real_openssl):
            r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
            rc, out = r.returncode, r.stdout + r.stderr
        elif name == "openssl":
            sig, path = args[args.index("-signature") + 1], args[-1]
            with open(path, "rb") as f:
                want = b"GOOD:" + hashlib.sha256(f.read()).hexdigest().encode()
            with open(sig, "rb") as f:
                ok = f.read() == want
            rc, out = (0, "Verified OK\n") if ok else (1, "Verification failure\n")
        else:
            rc, out = 0, ""
        if check and rc != 0:
            raise RuntimeError(f"{args[0]} failed")
        return subprocess.CompletedProcess(args, rc, out, "")

    def names(self):
        return [" ".join(c[:3]) for c in self.calls]


def fake_sign(path):
    with open(path, "rb") as f:
        sig = b"GOOD:" + hashlib.sha256(f.read()).hexdigest().encode()
    with open(path + ".sig", "wb") as f:
        f.write(sig)


class PiEnv(unittest.TestCase):
    """Every test gets its own fake box: factory/, data/, run/ in a temp folder."""

    def setUp(self):
        self.tmp = TempDir("gsb_pi_test_")
        self.old_env = {k: os.environ.get(k) for k in ("GSB_ROOT", "GSB_DATA", "GSB_FACTORY", "GSB_RUN_DIR",
                                                        "GSB_PUBKEY", "GSB_HUB_URL")}
        t = self.tmp.path
        os.environ.update(GSB_ROOT=t, GSB_DATA=os.path.join(t, "data"), GSB_FACTORY=os.path.join(t, "factory"),
                          GSB_RUN_DIR=os.path.join(t, "run"), GSB_PUBKEY=os.path.join(t, "pub.pem"),
                          GSB_HUB_URL="http://127.0.0.1:9")
        for d in ("data", "factory", "run"):
            os.makedirs(os.path.join(t, d))
        with open(os.path.join(t, "pub.pem"), "w") as f:
            f.write("test key, not real\n")
        with open(os.path.join(t, "factory", "VERSION"), "w") as f:
            f.write("0.1.0\n")
        # a user quiz that no update may touch
        self.quiz = os.path.join(t, "data", "quizzes", "my-quiz", "quiz.json")
        os.makedirs(os.path.dirname(self.quiz))
        with open(self.quiz, "w") as f:
            f.write('{"title": "test only"}')

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def quiz_untouched(self):
        with open(self.quiz) as f:
            self.assertEqual(f.read(), '{"title": "test only"}')

    def release(self, ver, sign=True):
        out = os.path.join(self.tmp.path, "dist")
        path = make_release.build(out, ver=ver)
        if sign:
            fake_sign(path)
        return path


# ---------------------------------------------------------------- first boot + hotspot
class NetworkTest(PiEnv):
    def test_firstboot_makes_folders_and_keeps_its_passwords(self):
        a = network.firstboot()
        for sub in ("quizzes", "config", "saves", "trash", "app/releases"):
            self.assertTrue(os.path.isdir(os.path.join(paths.data(), sub)), sub)
        self.assertRegex(a["ssid"], r"^GameShow-[A-Z2-9]{4}$")
        self.assertRegex(a["password"], r"^[a-z2-9]{4}-[a-z2-9]{4}-[a-z2-9]{4}$")
        self.assertNotRegex(a["password"], r"[01lo]")          # no look-alike characters
        self.assertEqual(network.firstboot(), a)                # a second run changes nothing
        self.quiz_untouched()

    def test_hotspot_commands(self):
        network.firstboot()
        r = FakeRunner()
        cfg = network.start_hotspot(r)
        self.assertEqual([c[:3] for c in r.calls], [["nmcli", "connection", "delete"], ["nmcli", "connection", "add"],
                                                    ["nmcli", "connection", "up"]])
        add = r.calls[1]
        for k, v in (("802-11-wireless.mode", "ap"), ("ipv4.method", "shared"), ("ipv4.addresses", "192.168.4.1/24"),
                     ("wifi-sec.psk", cfg["password"]), ("ssid", cfg["ssid"]), ("wifi-sec.key-mgmt", "wpa-psk")):
            self.assertEqual(add[add.index(k) + 1], v, k)

    def test_update_network_uses_a_one_time_password_then_goes_back(self):
        cfg = network.firstboot()
        r = FakeRunner()
        once = network.update_network(True, r)
        psk = lambda: r.calls[-2][r.calls[-2].index("wifi-sec.psk") + 1]  # noqa: E731
        self.assertEqual(psk(), once)
        self.assertNotEqual(once, cfg["password"])
        self.assertGreaterEqual(len(once), 16)
        with open(os.path.join(paths.run(), "update-net.json")) as f:
            self.assertEqual(json.load(f)["password"], once)
        self.assertNotEqual(network.update_network(True, FakeRunner()), once)   # new every time
        network.update_network(False, r)
        self.assertEqual(psk(), cfg["password"])
        self.assertFalse(os.path.exists(os.path.join(paths.run(), "update-net.json")))


# ---------------------------------------------------------------- launcher
class LauncherTest(PiEnv):
    def make_release_dir(self, ver):
        d = os.path.join(paths.releases(), ver)
        os.makedirs(os.path.join(d, "gsb_hub"))
        os.makedirs(os.path.join(d, "web"))
        open(os.path.join(d, "gsb_hub", "__init__.py"), "w").close()
        with open(os.path.join(d, "VERSION"), "w") as f:
            f.write(ver)
        return d

    def state(self, **kw):
        s = {"current": None, "previous": None, "pending": False, "tries": 0, "failed": None, "last_error": None}
        s.update(kw)
        return s

    def test_choose(self):
        self.assertEqual(launcher.choose(self.state())[1], "factory")
        self.make_release_dir("1.0.0")
        self.make_release_dir("1.1.0")
        self.assertEqual(launcher.choose(self.state(current="1.0.0"))[1], "1.0.0")
        # a new version gets MAX_TRIES starts, then the previous one comes back
        s = self.state(current="1.1.0", previous="1.0.0", pending=True)
        for i in range(launcher.MAX_TRIES):
            folder, label, s = launcher.choose(s)
            self.assertEqual(label, "1.1.0")
        folder, label, s = launcher.choose(s)
        self.assertEqual((label, s["failed"], s["pending"]), ("1.0.0", "1.1.0", False))
        self.assertIn("did not start", s["last_error"])
        # a broken new folder: straight back
        shutil.rmtree(os.path.join(paths.releases(), "1.1.0", "web"))
        self.assertEqual(launcher.choose(self.state(current="1.1.0", previous="1.0.0", pending=True))[1], "1.0.0")
        # nothing usable: the factory copy
        self.assertEqual(launcher.choose(self.state(current="1.1.0", pending=True))[1], "factory")
        self.assertEqual(launcher.choose(self.state(current="9.9.9"))[1], "factory")

    class Child:
        def __init__(self, code=None):
            self.code, self.terminated = code, False

        def poll(self):
            return self.code

        def wait(self, timeout=None):
            if self.code is None:
                self.code = 0 if self.terminated else 0
            return self.code

        def terminate(self):
            self.terminated = True
            self.code = -15

        def kill(self):
            self.code = -9

    def test_run_confirms_a_healthy_new_version(self):
        self.make_release_dir("1.0.0")
        self.make_release_dir("1.1.0")
        from gsb_pi.util import write_json
        write_json(paths.state_file(), self.state(current="1.1.0", previous="1.0.0", pending=True))
        started = []
        child = self.Child()

        def popen(args, cwd, env):
            started.append((cwd, env["PYTHONPATH"]))
            return child
        answers = iter([False, True])          # not up yet, then up
        child.wait = lambda timeout=None: 0     # the hub later stops normally
        rc = launcher.run(["--port", "80"], health=lambda: next(answers, True), popen=popen, health_s=5,
                          sleep=lambda s: None)
        self.assertEqual(rc, 0)
        self.assertTrue(started[0][0].endswith(os.path.join("releases", "1.1.0")))
        s = launcher.load_state()
        self.assertEqual((s["current"], s["pending"], s["tries"]), ("1.1.0", False, 0))

    def test_run_restarts_a_hub_that_never_answers(self):
        self.make_release_dir("1.1.0")
        from gsb_pi.util import write_json
        write_json(paths.state_file(), self.state(current="1.1.0", pending=True))
        child = self.Child()
        rc = launcher.run([], health=lambda: False, popen=lambda *a, **k: child, health_s=0.05, sleep=lambda s: None)
        self.assertEqual(rc, 1)
        self.assertTrue(child.terminated)
        s = launcher.load_state()
        self.assertEqual((s["pending"], s["tries"]), (True, 1))     # counted; the next start may roll back


# ---------------------------------------------------------------- updater
def tar_with(members):
    """members: list of (TarInfo kwargs, bytes or None)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for kw, data in members:
            ti = tarfile.TarInfo(kw.pop("name"))
            for k, v in kw.items():
                setattr(ti, k, v)
            if data is not None:
                ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data) if data is not None else None)
    return buf.getvalue()


class UpdaterTest(PiEnv):
    def write_tar(self, members, name="t.tar.gz"):
        p = os.path.join(self.tmp.path, name)
        with open(p, "wb") as f:
            f.write(tar_with(members))
        return p

    def test_safe_extract_refuses_bad_paths_and_links(self):
        dest = os.path.join(self.tmp.path, "x")
        bad = [
            [({"name": "top/../evil.txt"}, b"x")],
            [({"name": "/etc/evil"}, b"x")],
            [({"name": "other/file"}, b"x")],
            [({"name": "top/link", "type": tarfile.SYMTYPE, "linkname": "/etc/passwd"}, None)],
            [({"name": "top/hard", "type": tarfile.LNKTYPE, "linkname": "top/a"}, None)],
            [({"name": "top/dev", "type": tarfile.CHRTYPE}, None)],
            [({"name": "top/c:evil"}, b"x")],
        ]
        for i, members in enumerate(bad):
            p = self.write_tar(members, f"bad{i}.tar.gz")
            with self.assertRaises(updater.UpdateError, msg=str(members)):
                updater.safe_extract(p, dest, "top")
        good = self.write_tar([({"name": "top", "type": tarfile.DIRTYPE}, None),
                               ({"name": "top/a/b.txt", "mode": 0o644}, b"hello")])
        updater.safe_extract(good, dest, "top")
        with open(os.path.join(dest, "a", "b.txt"), "rb") as f:
            self.assertEqual(f.read(), b"hello")

    def test_install_side_by_side_and_keep_previous(self):
        r = FakeRunner()
        res = updater.install(self.release("9.0.0"), r, restart=False)
        self.assertEqual(res, {"result": "installed", "version": "9.0.0"})
        s = launcher.load_state()
        self.assertEqual((s["current"], s["previous"], s["pending"]), ("9.0.0", None, True))
        rel = os.path.join(paths.releases(), "9.0.0")
        self.assertTrue(launcher.valid_release(rel))
        self.assertTrue(os.path.isfile(os.path.join(rel, "pi", "gsb_pi", "updater.py")))
        self.assertFalse(os.path.exists(os.path.join(rel, "tests")))
        updater.install(self.release("9.1.0"), r, restart=False)
        s = launcher.load_state()
        self.assertEqual((s["current"], s["previous"]), ("9.1.0", "9.0.0"))
        # same or older: nothing to do
        self.assertEqual(updater.install(self.release("9.0.0"), r, restart=False)["result"], "up_to_date")
        self.assertEqual(launcher.load_state()["current"], "9.1.0")
        self.quiz_untouched()

    def test_refuses_unsigned_or_tampered_files(self):
        r = FakeRunner()
        p = self.release("9.0.0", sign=False)
        with self.assertRaisesRegex(updater.UpdateError, "damaged or not from"):
            updater.install(p, r, restart=False)
        fake_sign(p)
        with open(p, "ab") as f:
            f.write(b"tampered")
        with self.assertRaisesRegex(updater.UpdateError, "damaged or not from"):
            updater.install(p, r, restart=False)
        os.remove(os.environ["GSB_PUBKEY"])
        with self.assertRaisesRegex(updater.UpdateError, "can't check for updates"):
            updater.install(p, r, restart=False)
        self.assertFalse(os.path.exists(paths.state_file()))
        self.assertEqual(os.listdir(paths.releases()) if os.path.isdir(paths.releases()) else [], [])
        self.quiz_untouched()

    def test_refuses_wrong_name_and_mismatched_version(self):
        r = FakeRunner()
        bad = os.path.join(self.tmp.path, "update.tar.gz")
        shutil.copy(self.release("9.0.0"), bad)
        with self.assertRaisesRegex(updater.UpdateError, "not an update file"):
            updater.install(bad, r, restart=False)
        # a release renamed to another version (VERSION inside says 9.0.0)
        renamed = os.path.join(self.tmp.path, "gsb-hub-9.5.0.tar.gz")
        shutil.copy(self.release("9.0.0", sign=False), renamed)
        fake_sign(renamed)
        with self.assertRaises(updater.UpdateError):
            updater.install(renamed, r, restart=False)
        self.assertIsNone(launcher.load_state()["current"])
        self.assertEqual([d for d in os.listdir(paths.releases()) if not d.startswith(".")], [])

    def test_restart_confirmed_cleans_old_versions(self):
        r = FakeRunner()
        for v in ("9.0.0", "9.1.0"):
            updater.install(self.release(v), r, restart=False)

        def confirm(args):                 # the launcher, after "systemctl restart": the new version answered
            s = launcher.load_state()
            s.update(pending=False, tries=0)
            from gsb_pi.util import write_json
            write_json(paths.state_file(), s)
            return 0, ""
        r.hooks["systemctl"] = confirm
        res = updater.install(self.release("9.2.0"), r, sleep=lambda s: None, confirm_s=5)
        self.assertEqual(res["result"], "updated")
        self.assertEqual(sorted(os.listdir(paths.releases())), ["9.1.0", "9.2.0"])
        with open(paths.update_status()) as f:
            self.assertEqual(json.load(f)["state"], "done")
        self.quiz_untouched()

    def test_restart_rolled_back_reports_failure(self):
        r = FakeRunner()
        updater.install(self.release("9.0.0"), r, restart=False)
        launcher_state = launcher.load_state()
        launcher_state["pending"] = False
        from gsb_pi.util import write_json
        write_json(paths.state_file(), launcher_state)

        def rollback(args):
            s = launcher.load_state()
            for _ in range(launcher.MAX_TRIES + 1):
                _, _, s = launcher.choose(s)
            write_json(paths.state_file(), s)
            return 0, ""
        r.hooks["systemctl"] = rollback
        with self.assertRaisesRegex(updater.UpdateError, "did not start"):
            updater.install(self.release("9.1.0"), r, sleep=lambda s: None, confirm_s=5)
        self.assertEqual(launcher.load_state()["current"], "9.0.0")
        with open(paths.update_status()) as f:
            self.assertEqual(json.load(f)["state"], "failed")

    def test_pick_assets_only_from_this_project(self):
        base = "https://github.com/owner/proj/releases/download/v9/"
        rel = {"assets": [{"name": n, "browser_download_url": base + n} for n in
                          ("gsb-hub-9.0.0.tar.gz", "gsb-hub-9.0.0.tar.gz.sig", "gsb-hub-9.1.0.tar.gz",
                           "gsb-hub-9.1.0.tar.gz.sig", "gsb-hub-9.2.0.tar.gz", "gameshow-ssd-9.img.xz")]}
        self.assertEqual(updater.pick_assets(rel, "owner/proj")[0], "9.1.0")    # 9.2.0 has no .sig
        with self.assertRaisesRegex(updater.UpdateError, "not this project"):
            updater.pick_assets(rel, "someone/else")
        rel["assets"][3]["browser_download_url"] = "https://evil.example/gsb-hub-9.1.0.tar.gz.sig"
        with self.assertRaisesRegex(updater.UpdateError, "not this project"):
            updater.pick_assets(rel, "owner/proj")
        with self.assertRaisesRegex(updater.UpdateError, "no update file"):
            updater.pick_assets({"assets": []}, "owner/proj")

    def test_online_downloads_and_installs(self):
        os.makedirs(os.path.join(paths.factory(), "pi"))
        with open(os.path.join(paths.factory(), "pi", "release.json"), "w") as f:
            json.dump({"repo": "owner/proj"}, f)
        src = self.release("9.3.0")
        base = "https://github.com/owner/proj/releases/download/v9.3.0/"
        rel = {"assets": [{"name": os.path.basename(p), "browser_download_url": base + os.path.basename(p)}
                          for p in (src, src + ".sig")]}
        got = []

        def fetch_file(url, dest, limit):
            got.append(url)
            shutil.copyfile(os.path.join(os.path.dirname(src), url.rsplit("/", 1)[1]), dest)
        r = FakeRunner()
        r.hooks["systemctl"] = lambda a: (self._confirm(), (0, ""))[1]
        res = updater.online(r, fetch_json=lambda u: rel, fetch_file=fetch_file)
        self.assertEqual(res["result"], "updated")
        self.assertEqual(len(got), 2)
        self.assertEqual(updater.online(r, fetch_json=lambda u: rel, fetch_file=fetch_file)["result"], "up_to_date")
        self.assertEqual([d for d in os.listdir(paths.app()) if d.startswith(".")], [])      # temp files gone
        self.quiz_untouched()

    def _confirm(self):
        from gsb_pi.util import write_json
        s = launcher.load_state()
        s.update(pending=False)
        write_json(paths.state_file(), s)

    def test_online_needs_a_repo(self):
        with self.assertRaisesRegex(updater.UpdateError, "can't check for updates"):
            updater.online(FakeRunner(), fetch_json=lambda u: {})

    def test_usb_stick(self):
        r = FakeRunner()
        with self.assertRaisesRegex(updater.UpdateError, "not a USB stick"):
            updater.from_usb("/dev/mmcblk0p1", r)
        stick = os.path.join(self.tmp.path, "stick", "gameshow-update")
        os.makedirs(stick)
        src = self.release("9.4.0")
        shutil.copy(src, stick)
        shutil.copy(src + ".sig", stick)

        def mount(args):
            shutil.copytree(os.path.dirname(stick), args[-1], dirs_exist_ok=True)
            return 0, ""
        r.hooks["blkid"] = lambda a: (0, "TYPE=vfat\nLABEL=STICK\n")
        r.hooks["mount"] = mount
        r.hooks["systemctl"] = lambda a: (self._confirm(), (0, ""))[1]
        res = updater.from_usb("sdb1", r)
        self.assertEqual(res["result"], "updated")
        mount_call = next(c for c in r.calls if c[0] == "mount")
        self.assertIn("ro,nosuid,nodev,noexec", mount_call)
        self.assertEqual(r.calls[-1][0], "umount")
        # the SSD's own parts are ignored
        r2 = FakeRunner()
        r2.hooks["blkid"] = lambda a: (0, "TYPE=vfat\nLABEL=GSBSPARE\n")
        self.assertEqual(updater.from_usb("sda1", r2)["result"], "ignored")
        r2.hooks["blkid"] = lambda a: (0, "TYPE=ext4\nLABEL=GSBDATA\n")
        self.assertEqual(updater.from_usb("sda3", r2)["result"], "ignored")
        self.quiz_untouched()


@unittest.skipUnless(OPENSSL, "openssl not installed here")
class RealSignatureTest(PiEnv):
    def test_real_ecdsa_signature(self):
        t = self.tmp.path
        key, pub = os.path.join(t, "throwaway-private.pem"), os.environ["GSB_PUBKEY"]
        subprocess.run([OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", key], check=True,
                       capture_output=True)
        subprocess.run([OPENSSL, "ec", "-in", key, "-pubout", "-out", pub], check=True, capture_output=True)
        p = self.release("9.0.0", sign=False)
        subprocess.run([OPENSSL, "dgst", "-sha256", "-sign", key, "-out", p + ".sig", p], check=True)
        r = FakeRunner(real_openssl=True)
        updater.verify_signature(p, p + ".sig", r)
        self.assertEqual(updater.install(p, r, restart=False)["result"], "installed")
        # another key's signature is refused
        other = os.path.join(t, "other.pem")
        subprocess.run([OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", other], check=True,
                       capture_output=True)
        subprocess.run([OPENSSL, "dgst", "-sha256", "-sign", other, "-out", p + ".sig", p], check=True)
        with self.assertRaises(updater.UpdateError):
            updater.verify_signature(p, p + ".sig", r)


# ---------------------------------------------------------------- hub radio flashing
class RadioFlashTest(PiEnv):
    def release_with_fw(self, ver, fw, data=b"\xe9fake image"):
        d = os.path.join(paths.releases(), ver, "firmware")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"hub-radio-{fw}.bin"), "wb") as f:
            f.write(data)
        with open(os.path.join(d, "manifest.json"), "w") as f:
            json.dump({"version": fw, "proto": 1, "chip": "esp32", "sha256": hashlib.sha256(data).hexdigest()}, f)
        return os.path.dirname(d)

    def test_command_matches_protocol_c1(self):
        cmd = radioflash.flash_command("/dev/serial/by-id/usb-Silicon_Labs_CP2102_X", "hub-radio-0.2.0.bin")
        self.assertEqual(cmd[1:], ["--chip", "esp32", "--port", "/dev/serial/by-id/usb-Silicon_Labs_CP2102_X",
                                   "--baud", "460800", "--before", "default_reset", "--after", "hard_reset",
                                   "write_flash", "0x0", "hub-radio-0.2.0.bin"])

    def test_no_firmware_or_already_current(self):
        rel = os.path.join(paths.releases(), "9.0.0")
        os.makedirs(rel)
        self.assertEqual(radioflash.after_update(rel, FakeRunner())["result"], "no_firmware")
        rel = self.release_with_fw("9.1.0", "0.2.0")
        r = FakeRunner()
        self.assertEqual(radioflash.after_update(rel, r, get_fw=lambda: "0.2.0", port="/dev/x")["result"], "up_to_date")
        self.assertEqual(r.calls, [])

    def test_flash_then_wait_for_hello(self):
        rel = self.release_with_fw("9.1.0", "0.2.0")
        seen = iter(["0.1.0", None, None, "0.2.0"])
        r = FakeRunner()
        res = radioflash.after_update(rel, r, get_fw=lambda: next(seen, "0.2.0"), port="/dev/x", sleep=lambda s: None)
        self.assertEqual(res, {"result": "flashed", "version": "0.2.0"})
        names = [os.path.basename(c[0]) + " " + c[1] for c in r.calls]
        self.assertEqual(names[0], "systemctl stop")                # the game's serial port is freed first
        self.assertIn("write_flash", r.calls[1])
        self.assertEqual(names[-1], "systemctl start")

    def test_damaged_image_rewrites_the_previous_one(self):
        old = self.release_with_fw("9.0.0", "0.1.0")
        new = self.release_with_fw("9.1.0", "0.2.0")
        with open(os.path.join(new, "firmware", "hub-radio-0.2.0.bin"), "ab") as f:
            f.write(b"broken")
        from gsb_pi.util import write_json
        write_json(paths.state_file(), {"current": "9.1.0", "previous": "9.0.0"})
        r = FakeRunner()
        res = radioflash.after_update(new, r, get_fw=lambda: "0.1.0", port="/dev/x", sleep=lambda s: None)
        self.assertEqual(res["result"], "failed")
        flashed = [c[-1] for c in r.calls if "write_flash" in c]
        self.assertEqual(flashed, [os.path.join(old, "firmware", "hub-radio-0.1.0.bin")])
        self.assertEqual(os.path.basename(r.calls[-1][0]) + " " + r.calls[-1][1], "systemctl start")

    def test_flashes_the_port_the_hub_found_the_radio_on(self):
        # a CH340 hub radio (WROOM-32U board): the hub's hello check names the port, not the chip
        rel = self.release_with_fw("9.1.0", "0.2.0")
        r = FakeRunner()
        res = radioflash.after_update(rel, r, get_fw=lambda: "0.1.0", sleep=lambda s: None, wait_s=0,
                                      get_port=lambda: "/dev/ttyUSB1", fallback_port=lambda: None)
        self.assertEqual(res["result"], "failed")       # wait_s=0: no hello with the new version (fine here)
        flashed = [c for c in r.calls if "write_flash" in c]
        self.assertEqual(flashed[0][flashed[0].index("--port") + 1], "/dev/ttyUSB1")

    def test_ch340_is_never_flashed_by_its_chip_alone(self):
        rel = self.release_with_fw("9.1.0", "0.2.0")
        by_id = os.path.join(self.tmp.path, "fakeroot", "dev", "serial", "by-id")
        os.makedirs(by_id)
        open(os.path.join(by_id, "usb-1a86_USB_Serial-if00-port0"), "w").close()     # a buzzer (or unknown) CH340
        self.assertIsNone(radioflash.find_port(os.path.join(self.tmp.path, "fakeroot")))
        r = FakeRunner()
        res = radioflash.after_update(rel, r, get_fw=lambda: None, sleep=lambda s: None, wait_s=0,
                                      get_port=lambda: None,
                                      fallback_port=lambda: radioflash.find_port(os.path.join(self.tmp.path, "fakeroot")))
        self.assertEqual(res, {"result": "no_radio"})
        self.assertEqual(r.calls, [])
        cp = os.path.join(by_id, "usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0")
        open(cp, "w").close()
        self.assertEqual(radioflash.find_port(os.path.join(self.tmp.path, "fakeroot")), cp)

    def test_radio_port_comes_from_the_hub_state(self):
        import http.server
        state = {"radio": {"connected": True, "fw": "0.1.0", "port": "/dev/ttyUSB0"}}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps(state).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            os.environ["GSB_HUB_URL"] = f"http://127.0.0.1:{srv.server_address[1]}"
            self.assertEqual(radioflash.radio_port(), "/dev/ttyUSB0")
            state["radio"]["port"] = None                  # fake radio over TCP: no serial port
            self.assertIsNone(radioflash.radio_port())
            state["radio"].update(connected=False, port="/dev/ttyUSB0")
            self.assertIsNone(radioflash.radio_port())
        finally:
            srv.shutdown()
            srv.server_close()


# ---------------------------------------------------------------- 2" screen
def sample_state(phase="lobby", quiz=True, radio=True):
    players = [{"id": i, "name": n, "color": c, "slot": i} for i, (n, c) in enumerate(
        [("Anna", "#ff3b30"), ("Bo", "#2f7bff"), ("Christoffer Mikkelsen-Andersen", "#ffcc00")], 1)]
    buzzers = [{"id": 1, "connected": True, "battery": 88, "rssi": -55},
               {"id": 2, "connected": True, "battery": 15, "rssi": -80},
               {"id": 3, "connected": False, "battery": 60, "rssi": None},
               {"id": 4, "connected": True, "battery": None, "rssi": -70}]
    return {"phase": phase, "quiz": {"title": "Q"} if quiz else None, "radio": {"connected": radio},
            "players": players, "buzzers": buzzers}


INFO = {"ssid": "GameShow-K7QX", "wifi_password": "ab3d-ef4h-jk5m", "host_password": "test-pass-not-real",
        "host_url": "http://192.168.4.1", "lan_ip": "192.168.1.57"}


class ScreenTest(unittest.TestCase):
    def check_bounds(self, ops):
        for op in ops:
            if op[0] == "rect":
                _, x, y, w, h, c = op
                self.assertTrue(0 <= x and 0 <= y and x + w <= layout.W and y + h <= layout.H, op)
            else:
                _, x, y, text, size, c, bold = op
                self.assertTrue(0 <= x and x + layout.approx_width(text, size) <= layout.W + 1, op)
                self.assertTrue(0 <= y and y + size <= layout.H + 2, op)

    def texts(self, ops):
        return [op[3] for op in ops if op[0] == "text"]

    def test_pages(self):
        lobby = sample_state()
        a = layout.build(lobby, INFO, now=0)
        b = layout.build(lobby, INFO, now=layout.PAGE_S)
        self.assertIn("GameShow-K7QX", self.texts(a))
        self.assertIn("test-pass-not-real", self.texts(a))
        self.assertIn("BUZZERS", self.texts(b))                     # the lobby switches between the two
        playing = layout.build(sample_state("question"), INFO, now=0)
        self.assertIn("BUZZERS", self.texts(playing))
        self.assertIn("NO SIGNAL", self.texts(playing))
        self.assertTrue(any(t.endswith("…") for t in self.texts(playing)))     # long name cut, not overflowing
        self.assertIn("No radio", self.texts(layout.build(sample_state("question", radio=False), INFO)))
        self.assertIn("Starting…", self.texts(layout.build(None, INFO, now=10, down_since=5)))
        self.assertIn("The show didn't start.", self.texts(layout.build(None, INFO, now=500, down_since=5)))
        upd = {"state": "downloading", "msg": "Downloading 0.2.0", "time": 0}
        self.assertIn("Updating…", self.texts(layout.build(lobby, INFO, upd, now=1)))
        old_fail = {"state": "failed", "msg": "x", "time": 0}
        self.assertNotIn("UPDATE", self.texts(layout.build(lobby, INFO, old_fail, now=1000)))
        for ops in (a, b, playing, layout.build(lobby, INFO, upd, now=1)):
            self.check_bounds(ops)

    def test_many_buzzers_fit(self):
        s = sample_state("question")
        s["buzzers"] = [{"id": i, "connected": True, "battery": 50, "rssi": -60} for i in range(1, 15)]
        ops = layout.build(s, INFO, now=0)
        self.check_bounds(ops)
        self.assertIn("+4 more", self.texts(ops))

    def test_rgb565_and_driver(self):
        self.assertEqual(render.rgb565([(255, 255, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)], 4, 1),
                         bytes([0xFF, 0xFF, 0xF8, 0x00, 0x00, 0x1F, 0x00, 0x00]))

        class Spi:
            def __init__(self):
                self.sent = []

            def writebytes(self, b):
                self.sent.append(bytes(b))

            def writebytes2(self, b):
                self.sent.append(bytes(b))

        class Pins:
            def __init__(self):
                self.log = []

            def write(self, pin, v):
                self.log.append((pin, v))
        spi, pins = Spi(), Pins()
        lcd = ST7789(spi, pins, rotation=90, sleep=lambda s: None)
        lcd.init()
        self.assertIn(bytes([0x3A]), spi.sent)
        self.assertEqual(spi.sent[spi.sent.index(bytes([0x3A])) + 1], bytes([0x55]))
        self.assertEqual(pins.log[-1], (18, 1))                     # backlight on last
        spi.sent.clear()
        lcd.show(bytes(320 * 240 * 2))
        self.assertEqual(spi.sent[1], bytes([0, 0, 1, 63]))         # columns 0..319 in landscape
        self.assertEqual(spi.sent[4], bytes([0x2C]))                # then the pixels
        self.assertEqual(sum(len(b) for b in spi.sent[5:]), 320 * 240 * 2)
        with self.assertRaises(ValueError):
            lcd.show(b"\0" * 10)

    def test_svg_preview(self):
        svg = render.to_svg(layout.build(sample_state(), INFO, now=0))
        self.assertTrue(svg.startswith("<svg") and "GameShow-K7QX" in svg)


# ---------------------------------------------------------------- packing + files
class ReleaseFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir("gsb_pi_rel_")

    def tearDown(self):
        self.tmp.cleanup()

    def test_same_bytes_and_right_contents(self):
        a = make_release.build(os.path.join(self.tmp.path, "a"), ver="9.9.9")
        b = make_release.build(os.path.join(self.tmp.path, "b"), ver="9.9.9")
        with open(a, "rb") as fa, open(b, "rb") as fb:
            self.assertEqual(fa.read(), fb.read())
        with tarfile.open(a) as tf:
            names = tf.getnames()
            self.assertIn("gsb-hub-9.9.9/VERSION", names)
            self.assertIn("gsb-hub-9.9.9/gsb_hub/web.py", names)
            self.assertIn("gsb-hub-9.9.9/pi/gsb_pi/launcher.py", names)
            self.assertIn("gsb-hub-9.9.9/web/show/index.html", names)
            self.assertIn("gsb-hub-9.9.9/web/themes/_fonts/inter/Inter-VF.ttf", names)     # shared theme fonts
            self.assertIn("gsb-hub-9.9.9/web/themes/_fonts/inter/OFL.txt", names)
        dest = os.path.join(self.tmp.path, "unpacked")
        updater.safe_extract(a, dest, "gsb-hub-9.9.9")                                 # the updater accepts it
        self.assertTrue(os.path.isfile(os.path.join(dest, "web", "themes", "_fonts", "oswald", "Oswald-VF.ttf")))
        with tarfile.open(a) as tf:
            names = tf.getnames()
            for n in names:
                self.assertNotIn("__pycache__", n)
                self.assertFalse(n.startswith("gsb-hub-9.9.9/tests"), n)
                self.assertFalse(n.startswith("gsb-hub-9.9.9/pi/build"), n)
                self.assertFalse(n.endswith(".pem") and "private" in n, n)
            sh = tf.extractfile("gsb-hub-9.9.9/pi/files/kiosk.sh").read()
            self.assertNotIn(b"\r\n", sh)
            self.assertEqual(tf.getmember("gsb-hub-9.9.9/pi/files/kiosk.sh").mode, 0o755)
            self.assertEqual(tf.getmember("gsb-hub-9.9.9/pi/files/gsb-run").mode, 0o755)
            self.assertTrue(all(m.isfile() or m.isdir() for m in tf.getmembers()))

    def test_radio_firmware_goes_in(self):
        t = self.tmp.path
        with open(os.path.join(t, "hub-radio-0.2.0.bin"), "wb") as f:
            f.write(b"img")
        with open(os.path.join(t, "manifest.json"), "w") as f:
            json.dump({"version": "0.2.0", "proto": 1, "chip": "esp32", "sha256": hashlib.sha256(b"img").hexdigest()}, f)
        p = make_release.build(os.path.join(t, "o"), os.path.join(t, "hub-radio-0.2.0.bin"),
                               os.path.join(t, "manifest.json"), ver="9.9.9")
        with tarfile.open(p) as tf:
            man = json.load(tf.extractfile("gsb-hub-9.9.9/firmware/manifest.json"))
            self.assertEqual(man["file"], "hub-radio-0.2.0.bin")
            self.assertEqual(tf.extractfile("gsb-hub-9.9.9/firmware/hub-radio-0.2.0.bin").read(), b"img")


class UnitFilesTest(unittest.TestCase):
    FILES = os.path.join(HUB, "pi", "files")

    def test_units_point_at_real_files(self):
        import configparser
        units = os.path.join(self.FILES, "systemd")
        names = sorted(os.listdir(units))
        self.assertIn("gsb-hub.service", names)
        for n in names:
            cp = configparser.RawConfigParser(strict=False, interpolation=None)
            cp.optionxform = str
            with open(os.path.join(units, n), encoding="utf-8") as f:
                cp.read_string(f.read())
            self.assertTrue(cp.has_section("Unit"), n)
            for sect in cp.sections():
                for key, val in cp.items(sect):
                    for line in val.splitlines():
                        for word in line.lstrip("-").split():
                            if word.startswith("/opt/gsb/factory/pi/files/"):
                                rel = word[len("/opt/gsb/factory/pi/files/"):]
                                self.assertTrue(os.path.isfile(os.path.join(self.FILES, rel)), f"{n}: {word}")
        # every unit the image enables exists
        with open(os.path.join(HUB, "pi", "build", "setup.sh"), encoding="utf-8") as f:
            setup = f.read()
        for n in ("gsb-firstboot.service", "gsb-network.service", "gsb-hub.service", "gsb-screen.service",
                  "gsb-kiosk.service", "gsb-update-request.path", "gsb-power-request.path"):
            self.assertIn(n, setup)
            self.assertIn(n, names)

    def test_no_password_in_the_pi_files(self):
        for dirpath, _, files in os.walk(os.path.join(HUB, "pi")):
            for fn in files:
                if fn.endswith((".pem",)):
                    with open(os.path.join(dirpath, fn), encoding="utf-8") as f:
                        self.assertNotIn("PRIVATE", f.read(), fn)

    @unittest.skipUnless(shutil.which("bash") and os.name != "nt", "bash -n runs on Linux")
    def test_shell_syntax(self):
        scripts = [os.path.join(self.FILES, n) for n in ("kiosk.sh", "grow-data.sh", "gsb-run", "power.sh")]
        scripts += [os.path.join(HUB, "pi", "build", n) for n in ("setup.sh", "make-image.sh")]
        for s in scripts:
            r = subprocess.run(["bash", "-n", s], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{s}: {r.stderr}")
            if shutil.which("dash") and s.endswith(("kiosk.sh", "grow-data.sh", "gsb-run", "power.sh")):
                r = subprocess.run(["dash", "-n", s], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, f"{s} (sh): {r.stderr}")

    @unittest.skipUnless(shutil.which("sh") and os.name != "nt", "runs the shell script on Linux")
    def test_power_script_with_a_fake_systemctl(self):
        """power.sh runs only 'systemctl poweroff' / 'systemctl reboot' (a fake systemctl here: nothing switches off)."""
        with tempfile.TemporaryDirectory(prefix="gsb_power_test_") as t:
            bin_dir, run = os.path.join(t, "bin"), os.path.join(t, "run")
            os.makedirs(bin_dir)
            os.makedirs(run)
            log = os.path.join(t, "calls.txt")
            fake = os.path.join(bin_dir, "systemctl")
            with open(fake, "w") as f:
                f.write(f'#!/bin/sh\necho "$@" >> "{log}"\n')
            os.chmod(fake, 0o755)
            env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""), GSB_RUN_DIR=run)
            script = os.path.join(self.FILES, "power.sh")
            for word, want in (("poweroff\n", "poweroff"), ("reboot\n", "reboot"), ("halt; rm -rf /\n", None), (None, None)):
                if os.path.exists(log):
                    os.remove(log)
                if word is not None:
                    with open(os.path.join(run, "power-request"), "w") as f:
                        f.write(word)
                r = subprocess.run(["sh", script], env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertFalse(os.path.exists(os.path.join(run, "power-request")))
                calls = open(log).read().split() if os.path.exists(log) else []
                self.assertEqual(calls, [want] if want else [], word)


if __name__ == "__main__":
    unittest.main()
