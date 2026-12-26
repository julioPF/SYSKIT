"""Point d'entrée Python, appelé par lib/main.zsh."""
import argparse
import sys
import time

from . import engine
from .models import SEVERITIES
from .report import terminal
from .snapshot import Snapshot


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="syskit_core")
    parser.add_argument("--raw", required=True)
    parser.add_argument("--modules", required=True, type=lambda text: text.split(","))
    parser.add_argument("--arch", required=True)
    parser.add_argument("--macos", required=True)
    parser.add_argument("--root", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--color", action="store_true")
    parser.add_argument("--fail-on", choices=SEVERITIES)
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ctx = {"arch": args.arch, "macos": args.macos, "root": args.root}
    try:
        scan = engine.analyse(Snapshot.load(args.raw), args.modules, ctx, time.time())
        text = terminal.render(scan, ctx, color=args.color, quiet=args.quiet)
    except Exception as error:  # 1 est réservé à --fail-on
        print(f"syskit : erreur interne : {error!r}", file=sys.stderr)
        return 3
    if text:
        print(text)

    if args.fail_on:
        blocking = SEVERITIES[:SEVERITIES.index(args.fail_on) + 1]
        if any(f.status == "fail" and f.severity in blocking for f in scan.findings):
            return 1
    return 0
