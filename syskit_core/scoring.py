"""Calcul du score et de la couverture."""
from typing import List, Optional, Tuple

from .models import Finding

WEIGHTS = {"critical": 20, "high": 10, "medium": 4, "low": 1, "info": 0}
CRITICAL_CAP = 50


def score(findings: List[Finding]) -> Tuple[Optional[int], Optional[int]]:
    """Renvoie (score, couverture) en pourcentage, None s'il n'y a rien à mesurer."""
    applicable = [f for f in findings if f.status != "not_applicable"]
    if not applicable:
        return None, None
    done = [f for f in applicable if f.status in ("pass", "fail")]
    coverage = 100 * len(done) // len(applicable)
    total = sum(WEIGHTS[f.severity] for f in done)
    if not total:
        return None, coverage
    passed = sum(WEIGHTS[f.severity] for f in done if f.status == "pass")
    # Arrondi vers le bas : jamais 100 s'il reste un échec.
    value = 100 * passed // total
    if any(f.status == "fail" and f.severity == "critical" for f in done):
        value = min(value, CRITICAL_CAP)
    return value, coverage
