"""Chargement des règles : gravités et textes, dans rules/<module>.json."""
import json
from pathlib import Path

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


def load(module: str) -> dict:
    return json.loads((RULES_DIR / f"{module}.json").read_text(encoding="utf-8"))
