"""Exécute l'analyse de chaque module demandé."""
from importlib import import_module
from importlib.util import find_spec
from typing import List

from . import rules
from .models import Fact, Finding, Scan
from .snapshot import Snapshot


def analyse(snapshot: Snapshot, modules: List[str], ctx: dict, now: float) -> Scan:
    """Un module système a un fichier dans parsers/, un module de sécurité dans checks/."""
    scan = Scan()
    for name in modules:
        if find_spec(f"{__package__}.checks.{name}"):
            scan.findings += _checks(name, snapshot, ctx)
        else:
            scan.facts[name] = _facts(name, snapshot, now)
    return scan


def _checks(name: str, snapshot: Snapshot, ctx: dict) -> List[Finding]:
    try:
        return import_module(f".checks.{name}", __package__).run(snapshot, rules.load(name), ctx)
    except Exception as error:  # un module défaillant n'arrête pas les autres
        return [Finding(
            id=name.upper(), module=name, status="unknown", severity="info",
            title=f"Module {name}", evidence=f"Erreur interne : {error!r}", why="", fix="",
        )]


def _facts(name: str, snapshot: Snapshot, now: float) -> List[Fact]:
    try:
        return import_module(f".parsers.{name}", __package__).parse(snapshot, now)
    except Exception as error:
        return [Fact("Erreur interne", repr(error))]
