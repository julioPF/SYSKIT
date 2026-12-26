"""Construction des résultats, commune aux modules de sécurité."""
from typing import Optional

from ..models import Finding
from ..snapshot import Capture

_REASONS = {
    "timeout": "La commande n'a pas répondu à temps.",
    "missing": "La commande n'existe pas sur ce Mac.",
    "denied": "Droit manquant.",
    "absent": "La donnée n'a pas été collectée.",
}


def result(module: str, id_: str, rule: dict, status: str, evidence: str,
           severity: Optional[str] = None, needs: Optional[str] = None) -> Finding:
    return Finding(
        id=id_, module=module, status=status, severity=severity or rule["severity"],
        title=rule["title_fail" if status == "fail" else "title"], evidence=evidence, why=rule["why"], fix=rule["fix"], needs=needs,
    )


def unknown(module: str, id_: str, rule: dict, capture: Capture) -> Finding:
    """Résultat « non vérifié », avec la raison."""
    if capture.usable:
        evidence = f"Réponse non reconnue : {capture.text[:200] or '(vide)'}"
    else:
        evidence = _REASONS[capture.status]
    needs = capture.needs if capture.status == "denied" else None
    return result(module, id_, rule, "unknown", evidence, needs=needs)
