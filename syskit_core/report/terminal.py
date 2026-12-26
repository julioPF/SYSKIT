"""Rapport affiché dans le terminal."""
from typing import List

from ..models import SEVERITIES, Finding, Scan
from ..scoring import score

_LABELS = {
    "critical": ("CRITIQUE", "1;31"), "high": ("ÉLEVÉ", "31"), "medium": ("MOYEN", "33"),
    "low": ("FAIBLE", "36"), "info": ("INFO", "2"),
}
_NEEDS = {
    "root": "droits root : relancer avec sudo",
    "fda": "accès complet au disque : l'accorder au terminal dans Réglages Système",
}


def render(scan: Scan, ctx: dict, color: bool = False, quiet: bool = False) -> str:
    def paint(text, code):
        return f"\033[{code}m{text}\033[0m" if color else text

    lines: List[str] = []
    if not quiet:
        root = "root" if ctx["root"] else "sans root"
        lines += [paint(f"syskit · macOS {_clean(ctx['macos'])} · {_clean(ctx['arch'])} · {root}", "1"), ""]
        for name, facts in scan.facts.items():
            lines.append(paint(name, "1"))
            lines += [f"  {f.label:<16}{_clean(f.value) if f.value else 'indisponible'}" for f in facts]
            lines.append("")

    failed = sorted((f for f in scan.findings if f.status == "fail"),
                    key=lambda f: (SEVERITIES.index(f.severity), f.id))
    for f in failed:
        label, code = _LABELS[f.severity]
        lines += [f"{paint(f'{label:<9}', code)} {f.id}  {f.title}",
                  f"          preuve    {_clean(f.evidence)}",
                  f"          risque    {f.why}",
                  f"          corriger  {f.fix}", ""]
    if quiet or not scan.findings:
        return "\n".join(lines).rstrip()

    unknown = _with_status(scan, "unknown")
    if unknown:
        lines.append(paint(f"NON VÉRIFIÉ ({len(unknown)})", "33"))
        for f in unknown:
            reason = _NEEDS.get(f.needs) or _clean(f.evidence)
            lines.append(f"  {f.id}  {f.title} : {reason}")
        lines.append("")
    passed = _with_status(scan, "pass")
    if passed:
        lines.append(paint(f"OK ({len(passed)})", "32"))
        lines += [f"  {f.id}  {f.title}" for f in passed]
        lines.append("")

    value, coverage = score(scan.findings)
    shown = "—" if value is None else f"{value}/100"
    lines.append(paint(f"Score {shown} · couverture {coverage or 0} %", "1"))
    return "\n".join(lines)


def _with_status(scan: Scan, status: str) -> List[Finding]:
    return [f for f in scan.findings if f.status == status]


def _clean(text: str) -> str:
    """Une seule ligne, sans caractère capable de piloter le terminal."""
    return "".join(c if c.isprintable() else "\N{REPLACEMENT CHARACTER}" for c in " ".join(text.split()))
