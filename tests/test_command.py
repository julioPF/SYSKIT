"""Tests de la commande syskit, avec de fausses commandes macOS."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FAKES = {
    "uname": 'case $1 in -s) echo Darwin;; -r) echo 24.2.0;; *) echo arm64;; esac',
    "sw_vers": 'if [ "$1" = -productVersion ]; then echo 15.2; else '
               'printf "ProductName:\\tmacOS\\nProductVersion:\\t15.2\\nBuildVersion:\\t24C101\\n"; fi',
    "sysctl": 'case $2 in hw.optional.arm64) echo 1;; kern.boottime) echo "{ sec = 1700000000, usec = 0 }";; esac',
    "csrutil": 'if [ "$1" = status ]; then echo "System Integrity Protection status: enabled."; '
               'else echo "Authenticated Root status: enabled"; fi',
    "spctl": 'echo "assessments enabled"',
    "system_profiler": 'echo "          Secure Boot: Reduced Security"',
}

# Même démarrage que le script syskit, avec les fausses commandes en premier.
LAUNCHER = """
SYSKIT_ROOT=$1; fakes=$2; python=$3; shift 3
path=($fakes /usr/bin /bin)
for f in ui env run main; do source "$SYSKIT_ROOT/lib/$f.zsh"; done
env_python_candidates() { [[ -n $python ]] && print -r -- $python }
syskit_main "$@"
"""


class CommandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.fakes = self.dir / "fakes"
        self.tmp = self.dir / "tmp"
        self.fakes.mkdir()
        self.tmp.mkdir()
        for name, body in FAKES.items():
            self.fake(name, body)

    def fake(self, name, body):
        path = self.fakes / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def popen(self, *args, python=sys.executable):
        return subprocess.Popen(
            ["zsh", "-f", "-c", LAUNCHER, "syskit", str(ROOT), str(self.fakes), python, *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
            env={**os.environ, "TMPDIR": str(self.tmp)},
        )

    def syskit(self, *args, **kwargs):
        process = self.popen(*args, **kwargs)
        out, err = process.communicate(timeout=30)
        self.assertEqual(list(self.tmp.iterdir()), [], "dossier temporaire non supprimé")
        return process.returncode, out, err

    def test_scan(self):
        code, out, err = self.syskit("scan")
        self.assertEqual((code, err), (0, ""))
        for text in ("macOS 15.2 (24C101)", "INT-004", "Reduced Security", "OK (3)", "couverture 100 %"):
            self.assertIn(text, out)

    def test_info_and_audit(self):
        self.assertNotIn("INT-", self.syskit("info")[1])
        self.assertNotIn("Noyau", self.syskit("audit")[1])

    def test_only_and_skip(self):
        self.assertNotIn("INT-", self.syskit("scan", "--only", "os")[1])
        self.assertNotIn("INT-", self.syskit("scan", "--only=os")[1])
        self.assertNotIn("Noyau", self.syskit("scan", "--skip", "os")[1])

    def test_fail_on(self):
        self.assertEqual(self.syskit("audit", "--fail-on", "medium")[0], 1)
        self.assertEqual(self.syskit("audit", "--fail-on", "high")[0], 0)

    def test_usage_errors(self):
        for args in (["nimporte"], ["scan", "--inconnu"], ["scan", "--only"], ["scan", "extra"],
                     ["scan", "--only", "absent"], ["scan", "--skip", "absent"],
                     ["audit", "--only", "os"], ["scan", "--skip", "os,integrity"],
                     ["scan", "--fail-on", "enorme"], ["scan", "--only", "../lib/ui"]):
            with self.subTest(args):
                code, out, err = self.syskit(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("syskit :", err)

    def test_help(self):
        for args in ([], ["help"], ["--help"], ["scan", "--help"]):
            code, out, _ = self.syskit(*args)
            self.assertEqual(code, 0)
            self.assertIn("syskit scan", out)

    def test_not_macos(self):
        self.fake("uname", "echo Linux")
        code, _, err = self.syskit("scan")
        self.assertEqual(code, 3)
        self.assertIn("macOS", err)

    def test_old_macos_warns(self):
        self.fake("sw_vers", "echo 13.6")
        code, _, err = self.syskit("scan")
        self.assertEqual(code, 0)
        self.assertIn("macOS 14", err)

    def test_no_python(self):
        code, _, err = self.syskit("scan", python="")
        self.assertEqual(code, 3)
        self.assertIn("xcode-select --install", err)

    def test_too_old_python(self):
        self.fake("oldpython", "exit 1")
        self.assertEqual(self.syskit("scan", python=str(self.fakes / "oldpython"))[0], 3)

    def test_list(self):
        code, out, _ = self.syskit("list")
        self.assertEqual(code, 0)
        self.assertIn("integrity", out)
        self.assertIn("os", out)

    def test_doctor(self):
        code, out, _ = self.syskit("doctor")
        self.assertEqual(code, 0)
        self.assertIn(sys.executable, out)
        self.assertIn("csrutil", out)

    def test_doctor_without_python(self):
        self.assertEqual(self.syskit("doctor", python="")[0], 3)

    def test_interrupt_cleans_up(self):
        self.fake("spctl", f"echo $$ > '{self.dir}/pid'; exec sleep 30")
        process = self.popen("scan")
        pid_file = self.dir / "pid"
        deadline = time.monotonic() + 10
        while not (pid_file.exists() and pid_file.read_text().strip()):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.02)
        self.assertEqual([p.stat().st_mode & 0o777 for p in self.tmp.iterdir()], [0o700])
        process.send_signal(signal.SIGINT)
        process.communicate(timeout=10)
        self.assertEqual(process.returncode, 130)
        self.assertEqual(list(self.tmp.iterdir()), [])
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)

    def test_real_script_through_symlink_and_spaces(self):
        copy = self.dir / "mon dossier"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        link = self.dir / "lien"
        link.symlink_to(copy / "syskit")
        done = subprocess.run([str(link), "list"], capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("integrity", done.stdout)


if __name__ == "__main__":
    unittest.main()
