"""Tests de lib/run.zsh."""
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class RunCmdTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)

    def run_cmd(self, call, root=0, fda=0):
        script = (
            'source "$1/lib/run.zsh"; SYSKIT_RAW="$2"; '
            f"SYSKIT_IS_ROOT={root}; SYSKIT_HAS_FDA={fda}; {call}"
        )
        subprocess.run(
            ["zsh", "-f", "-c", script, "test", str(ROOT), str(self.raw)],
            check=True, timeout=20,
        )
        lines = (self.raw / "manifest.tsv").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        return lines[0].split("\t")

    def out(self, name):
        return (self.raw / name).read_text()

    def test_ok(self):
        row = self.run_cmd("run_cmd m.a none 5 echo bonjour")
        self.assertEqual(row[:4], ["m.a", "none", "ok", "0"])
        self.assertTrue(row[4].isdigit())
        self.assertEqual(self.out("m.a.out"), "bonjour\n")

    def test_failed_keeps_code_and_stderr(self):
        row = self.run_cmd("run_cmd m.a none 5 sh -c 'echo aie >&2; exit 3'")
        self.assertEqual(row[2:4], ["failed", "3"])
        self.assertEqual(self.out("m.a.err"), "aie\n")

    def test_missing(self):
        row = self.run_cmd("run_cmd m.a none 5 commande-inexistante")
        self.assertEqual(row[2:4], ["missing", "-"])

    def test_denied_without_root(self):
        row = self.run_cmd("run_cmd m.a root 5 echo x")
        self.assertEqual(row[1:4], ["root", "denied", "-"])
        self.assertFalse((self.raw / "m.a.out").exists())

    def test_root_allowed(self):
        self.assertEqual(self.run_cmd("run_cmd m.a root 5 echo x", root=1)[2], "ok")

    def test_denied_without_fda(self):
        self.assertEqual(self.run_cmd("run_cmd m.a fda 5 echo x")[2], "denied")

    def test_fda_allowed(self):
        self.assertEqual(self.run_cmd("run_cmd m.a fda 5 echo x", fda=1)[2], "ok")

    def test_timeout(self):
        start = time.monotonic()
        row = self.run_cmd("run_cmd m.a none 1 sleep 30")
        self.assertEqual(row[2], "timeout")
        self.assertLess(time.monotonic() - start, 4)

    def test_timeout_when_term_is_ignored(self):
        row = self.run_cmd(
            "run_cmd m.a none 1 sh -c 'trap \"\" TERM; while :; do sleep 0.1; done'")
        self.assertEqual(row[2], "timeout")

    def test_arguments_are_preserved(self):
        self.run_cmd("run_cmd m.a none 5 printf '%s|' 'a b' '*' ''")
        self.assertEqual(self.out("m.a.out"), "a b|*||")

    def test_stdin_is_closed(self):
        self.assertEqual(self.run_cmd("run_cmd m.a none 5 cat")[2], "ok")
