"""Lecture du dossier brut écrit par les collecteurs zsh."""
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional


@dataclass
class Capture:
    """Sortie d'une commande."""

    status: str = "absent"  # ou ok, failed, timeout, missing, denied
    needs: Optional[str] = None
    code: Optional[int] = None
    out: str = ""
    err: str = ""

    @property
    def usable(self) -> bool:
        """La commande est allée au bout. Un code non nul n'est pas forcément une erreur."""
        return self.status in ("ok", "failed")

    @property
    def text(self) -> str:
        return f"{self.out}\n{self.err}".strip()


class Snapshot:
    def __init__(self, captures: Dict[str, Capture]):
        self._captures = captures

    @classmethod
    def load(cls, path) -> "Snapshot":
        path = Path(path)
        manifest = path / "manifest.tsv"
        captures = {}
        if manifest.exists():
            for line in _read(manifest).splitlines():
                id_, needs, status, code, _ms = line.split("\t")
                captures[id_] = Capture(
                    status=status,
                    needs=None if needs == "none" else needs,
                    code=None if code == "-" else int(code),
                    out=_read(path / f"{id_}.out"),
                    err=_read(path / f"{id_}.err"),
                )
        return cls(captures)

    def get(self, id_: str) -> Capture:
        return self._captures.get(id_, Capture())


def _read(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8", "replace")
    except FileNotFoundError:
        return ""
