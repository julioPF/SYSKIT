"""Version de macOS et durée depuis le démarrage."""
import re
from typing import List, Optional

from ..models import Fact
from ..snapshot import Snapshot


def parse(snapshot: Snapshot, now: float) -> List[Fact]:
    kernel = _line(snapshot, "os.kernel")
    return [
        Fact("Version", _version(snapshot)),
        Fact("Noyau", f"Darwin {kernel}" if kernel else None),
        Fact("Architecture", _line(snapshot, "os.arch")),
        Fact("Allumé depuis", _uptime(snapshot, now)),
    ]


def _line(snapshot: Snapshot, id_: str) -> Optional[str]:
    capture = snapshot.get(id_)
    return (capture.out.strip() or None) if capture.status == "ok" else None


def _version(snapshot: Snapshot) -> Optional[str]:
    values = dict(re.findall(r"^(\w+):\s*(.+?)\s*$", _line(snapshot, "os.version") or "", re.M))
    if "ProductVersion" not in values:
        return None
    text = f"{values.get('ProductName', 'macOS')} {values['ProductVersion']}"
    return f"{text} ({values['BuildVersion']})" if "BuildVersion" in values else text


def _uptime(snapshot: Snapshot, now: float) -> Optional[str]:
    match = re.search(r"\bsec = (\d+)", _line(snapshot, "os.boottime") or "")
    if not match:
        return None
    minutes = max(0, int(now) - int(match.group(1))) // 60
    return f"{minutes // 1440} j {minutes // 60 % 24} h {minutes % 60} min"
