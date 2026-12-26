"""Structures partagées par les modules."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional

# De la plus grave à la moins grave.
SEVERITIES = ("critical", "high", "medium", "low", "info")


@dataclass
class Fact:
    """Information sur le système. `value` vaut None si elle n'a pas pu être lue."""

    label: str
    value: Optional[str]


@dataclass
class Finding:
    """Résultat d'un contrôle de sécurité."""

    id: str
    module: str
    status: str  # pass, fail, unknown ou not_applicable
    severity: str
    title: str
    evidence: str
    why: str
    fix: str
    needs: Optional[str] = None  # root, fda ou None


@dataclass
class Scan:
    facts: Dict[str, List[Fact]] = field(default_factory=dict)
    findings: List[Finding] = field(default_factory=list)
