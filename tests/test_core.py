"""Tests de l'analyse Python, à partir de sorties macOS enregistrées."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from syskit_core import cli, rules, scoring
from syskit_core.checks import integrity
from syskit_core.models import Finding
from syskit_core.parsers import os as os_parser
from syskit_core.snapshot import Snapshot

SIP = "System Integrity Protection status: "
SSV = "Authenticated Root status: "
NVRAM = "94b73556-2197-4702-82a8-3e1337dafbfb:AppleSecureBootPolicy\t"


def bridge(level):
    return f"Controller:\n\n      Boot Policy:\n\n          Secure Boot: {level}\n"


GOOD = {
    "integrity.sip": SIP + "enabled.\n",
    "integrity.gatekeeper": "assessments enabled\n",
    "integrity.sealed": SSV + "enabled\n",
    "integrity.secureboot": bridge("Full Security"),
}


class RawDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name)

    def record(self, id_, out="", err="", status="ok", needs="none", code="0"):
        if status in ("ok", "failed", "timeout"):
            (self.raw / f"{id_}.out").write_bytes(
                out if isinstance(out, bytes) else out.encode())
            (self.raw / f"{id_}.err").write_text(err)
        with (self.raw / "manifest.tsv").open("a") as manifest:
            manifest.write(f"{id_}\t{needs}\t{status}\t{code}\t12\n")

    def record_all(self, **changes):
        for id_, out in {**GOOD, **{f"integrity.{k}": v for k, v in changes.items()}}.items():
            if out is not None:
                self.record(id_, out)


class SnapshotTest(RawDirCase):
    def test_absent_capture_and_missing_manifest(self):
        capture = Snapshot.load(self.raw).get("x.y")
        self.assertEqual(capture.status, "absent")
        self.assertFalse(capture.usable)

    def test_invalid_utf8_does_not_crash(self):
        self.record("x.y", b"caf\xe9")
        self.assertIn("caf", Snapshot.load(self.raw).get("x.y").out)

    def test_timeout_output_is_not_usable(self):
        self.record("x.y", "partiel", status="timeout")
        self.assertFalse(Snapshot.load(self.raw).get("x.y").usable)


class OsParserTest(RawDirCase):
    def facts(self, now=1_700_100_000):
        return {f.label: f.value for f in os_parser.parse(Snapshot.load(self.raw), now)}

    def test_values(self):
        self.record("os.version", "ProductName:\t\tmacOS\nProductVersion:\t\t15.2\nBuildVersion:\t\t24C101\n")
        self.record("os.kernel", "24.2.0\n")
        self.record("os.arch", "arm64\n")
        self.record("os.boottime", "{ sec = 1700000000, usec = 42 } Tue Nov 14 22:13:20 2023\n")
        self.assertEqual(self.facts(), {
            "Version": "macOS 15.2 (24C101)",
            "Noyau": "Darwin 24.2.0",
            "Architecture": "arm64",
            "Allumé depuis": "1 j 3 h 46 min",
        })

    def test_missing_data_is_none(self):
        self.assertEqual(set(self.facts().values()), {None})

    def test_unexpected_output_is_none(self):
        for key in ("version", "boottime"):
            self.record(f"os.{key}", "???\n")
        facts = self.facts()
        self.assertIsNone(facts["Version"])
        self.assertIsNone(facts["Allumé depuis"])


class IntegrityTest(RawDirCase):
    def check(self, arch="arm64"):
        found = integrity.run(Snapshot.load(self.raw), rules.load("integrity"), {"arch": arch})
        self.assertEqual(sorted(f.id for f in found), ["INT-001", "INT-002", "INT-003", "INT-004"])
        return {f.id: f for f in found}

    def assertResult(self, id_, status, severity=None, arch="arm64", **changes):
        self.record_all(**changes)
        finding = self.check(arch)[id_]
        self.assertEqual(finding.status, status)
        if severity:
            self.assertEqual(finding.severity, severity)
        return finding

    def test_all_good(self):
        self.record_all()
        self.assertEqual({f.status for f in self.check().values()}, {"pass"})

    def test_sip_disabled(self):
        finding = self.assertResult("INT-001", "fail", "critical", sip=SIP + "disabled.\n")
        self.assertIn("disabled", finding.evidence)
        self.assertIn("csrutil enable", finding.fix)
        self.assertEqual(finding.title, "SIP est désactivé ou affaibli")

    def test_sip_custom(self):
        self.assertResult("INT-001", "fail", sip=SIP + "unknown (Custom Configuration).\n\n"
                          "Configuration:\n\tApple Internal: disabled\n\tKext Signing: enabled\n")

    def test_gatekeeper_disabled_on_stderr_with_exit_code(self):
        self.record("integrity.gatekeeper", "", "assessments disabled\n", "failed", code="1")
        self.assertEqual(self.check()["INT-002"].status, "fail")

    def test_sealed_disabled(self):
        self.assertResult("INT-003", "fail", "high", sealed=SSV + "disabled\n")

    def test_secure_boot_reduced(self):
        self.assertResult("INT-004", "fail", "medium", secureboot=bridge("Reduced Security"))

    def test_secure_boot_permissive(self):
        self.assertResult("INT-004", "fail", "high", secureboot=bridge("Permissive Security"))

    def test_secure_boot_intel(self):
        for value, status, severity in (
            ("%02", "pass", "medium"), ("%01", "fail", "medium"), ("%00", "fail", "high")):
            with self.subTest(value):
                (self.raw / "manifest.tsv").unlink(missing_ok=True)
                self.assertResult("INT-004", status, severity, "x86_64", secureboot=NVRAM + value + "\n")

    def test_secure_boot_intel_without_t2_is_unknown(self):
        # Réponse relevée sur macOS 15.8.
        self.record("integrity.secureboot", "", "nvram: Error getting variable - '94b73556:AppleSecureBootPolicy': "
                    "(iokit/common) data was not found\n", "failed", code="1")
        finding = self.check("x86_64")["INT-004"]
        self.assertEqual(finding.status, "unknown")
        self.assertIn("puce T2", finding.evidence)

    def test_nothing_collected_is_unknown(self):
        self.assertEqual({f.status for f in self.check().values()}, {"unknown"})

    def test_unexpected_output_is_unknown_with_evidence(self):
        for key in ("sip", "gatekeeper", "sealed", "secureboot"):
            self.record(f"integrity.{key}", "nouveau format\n")
        for finding in self.check().values():
            self.assertEqual(finding.status, "unknown")
            self.assertIn("nouveau format", finding.evidence)

    def test_denied_reports_needed_right(self):
        self.record("integrity.sip", status="denied", needs="root")
        self.assertEqual(self.check()["INT-001"].needs, "root")


def finding(status, severity="high", evidence="", id_="T-1", needs=None):
    return Finding(id_, "t", status, severity, "Titre", evidence, "Pourquoi", "Corriger", needs)


class ScoringTest(unittest.TestCase):
    def test_nothing_evaluated(self):
        self.assertEqual(scoring.score([]), (None, None))
        self.assertEqual(scoring.score([finding("unknown")]), (None, 0))

    def test_weights(self):
        self.assertEqual(scoring.score([finding("pass", "high"), finding("fail", "high")]), (50, 100))
        self.assertEqual(scoring.score([finding("pass", "high"), finding("fail", "medium")]), (71, 100))

    def test_critical_caps_at_50(self):
        many = [finding("pass", "high")] * 20
        self.assertEqual(scoring.score(many + [finding("fail", "critical")]), (50, 100))

    def test_never_100_with_a_failure(self):
        many = [finding("pass", "critical")] * 50
        self.assertEqual(scoring.score(many + [finding("fail", "low")])[0], 99)

    def test_unknown_lowers_coverage_only(self):
        self.assertEqual(scoring.score([finding("pass"), finding("unknown")]), (100, 50))
        self.assertEqual(scoring.score([finding("pass"), finding("not_applicable")]), (100, 100))


class CliTest(RawDirCase):
    def run_cli(self, *extra, modules="integrity"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--raw", str(self.raw), "--modules", modules,
                             "--arch", "arm64", "--macos", "15.2", *extra])
        return code, out.getvalue(), err.getvalue()

    def test_good_report(self):
        self.record_all()
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("100/100", out)
        self.assertNotIn("\033", out)

    def test_fail_on(self):
        self.record_all(secureboot=bridge("Reduced Security"))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.run_cli("--fail-on", "medium")[0], 1)
        self.assertEqual(self.run_cli("--fail-on", "high")[0], 0)

    def test_unknown_is_shown_with_reason(self):
        self.record_all(sip=None)
        self.record("integrity.sip", status="denied", needs="root")
        _, out, _ = self.run_cli()
        self.assertIn("NON VÉRIFIÉ", out)
        self.assertIn("droits root", out)
        self.assertIn("couverture 75 %", out)

    def test_info_only_has_no_score(self):
        _, out, _ = self.run_cli(modules="os")
        self.assertIn("indisponible", out)
        self.assertNotIn("Score", out)

    def test_quiet_shows_only_failures(self):
        self.record_all(sealed=SSV + "disabled\n")
        _, out, _ = self.run_cli("--quiet", modules="os,integrity")
        self.assertIn("INT-003", out)
        self.assertNotIn("INT-001", out)
        self.assertNotIn("Noyau", out)

    def test_crashing_module_becomes_unknown(self):
        self.record_all()
        with mock.patch.object(integrity, "run", side_effect=ValueError("boum")):
            code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("NON VÉRIFIÉ", out)
        self.assertIn("boum", out)

    def test_internal_error_is_3_not_1(self):
        with mock.patch.object(cli.engine, "analyse", side_effect=ValueError("boum")):
            code, _, err = self.run_cli()
        self.assertEqual(code, 3)
        self.assertIn("boum", err)

    def test_control_characters_are_neutralised(self):
        self.record_all(sip=SIP + "disabled.\x1b[2J\x07\x9b\n")
        _, out, _ = self.run_cli()
        for char in "\x1b\x07\x9b":
            self.assertNotIn(char, out)

    def test_color(self):
        self.record_all(sip=SIP + "disabled.\n")
        self.assertIn("\033[", self.run_cli("--color")[1])


if __name__ == "__main__":
    unittest.main()
