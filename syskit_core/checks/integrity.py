"""SIP, Gatekeeper, volume système scellé et démarrage sécurisé."""
import re
from typing import List

from ..models import Finding
from ..snapshot import Snapshot
from .base import result, unknown

MODULE = "integrity"

# contrôle, donnée, motif de réussite, motif d'échec
_STATES = (
    ("INT-001", "integrity.sip",
     r"Integrity Protection status: enabled\b.*",
     r"Integrity Protection status: (?:disabled\b|.*Custom Configuration).*"),
    ("INT-002", "integrity.gatekeeper", r"assessments enabled", r"assessments disabled"),
    ("INT-003", "integrity.sealed",
     r"Authenticated Root status: enabled\b.*", r"Authenticated Root status: disabled\b.*"),
)

# Apple Silicon : system_profiler. Intel avec puce T2 : variable NVRAM.
_BOOT_ARM = r"Secure Boot: (?P<level>Full|Reduced|Medium|Permissive|No) Security"
_BOOT_INTEL = r"AppleSecureBootPolicy\s+(?P<level>%0[012])"
_BOOT_FULL = ("Full", "%02")
_BOOT_NONE = ("Permissive", "No", "%00")


def run(snapshot: Snapshot, rules: dict, ctx: dict) -> List[Finding]:
    findings = [_state(snapshot, rules, *state) for state in _STATES]
    findings.append(_secure_boot(snapshot, rules["INT-004"], ctx["arch"]))
    return findings


def _state(snapshot, rules, id_, source, good, bad) -> Finding:
    capture = snapshot.get(source)
    if capture.usable:
        # L'échec d'abord : dans le doute, ne pas conclure que tout va bien.
        for status, pattern in (("fail", bad), ("pass", good)):
            match = re.search(pattern, capture.text)
            if match:
                return result(MODULE, id_, rules[id_], status, match.group(0).strip())
    return unknown(MODULE, id_, rules[id_], capture)


def _secure_boot(snapshot, rule, arch) -> Finding:
    capture = snapshot.get("integrity.secureboot")
    pattern = _BOOT_INTEL if arch == "x86_64" else _BOOT_ARM
    match = re.search(pattern, capture.text) if capture.usable else None
    if not match:
        if arch == "x86_64" and "data was not found" in capture.err:
            return result(MODULE, "INT-004", rule, "unknown",
                          "aucun niveau enregistré, sans doute un Mac Intel sans puce T2")
        return unknown(MODULE, "INT-004", rule, capture)
    level, evidence = match.group("level"), match.group(0)
    if level in _BOOT_FULL:
        return result(MODULE, "INT-004", rule, "pass", evidence)
    severity = rule["severity_unprotected"] if level in _BOOT_NONE else None
    return result(MODULE, "INT-004", rule, "fail", evidence, severity)
