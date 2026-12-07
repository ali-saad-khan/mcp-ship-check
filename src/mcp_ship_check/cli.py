"""Command line interface."""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .checks import CHECK_INFO, run_checks
from .report import to_json, to_markdown, to_text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mcp-ship-check", description="Pre-flight checker for MCP servers.")
    ap.add_argument("path", nargs="?", default=".", help="repository directory (default: .)")
    ap.add_argument("--command", help="server launch command; runs live checks (executes it!)")
    ap.add_argument("--live", action="store_true", help="run live checks using the repo's console script (executes it!)")
    ap.add_argument("--timeout", type=float, default=20.0, help="live handshake timeout in seconds")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true")
    g.add_argument("--markdown", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    ap.add_argument("--min-score", type=int, default=0, dest="min_score", help="exit 1 if the score is below this (0 disables)")
    ap.add_argument("--write", metavar="DIR", help="also write report.md and report.json into DIR (used by the GitHub Action)")
    ap.add_argument("--list-checks", action="store_true")
    ap.add_argument("--version", action="version", version=__version__)
    a = ap.parse_args(argv)
    if a.list_checks:
        for k, v in CHECK_INFO.items():
            print(f"{k:24} {v}")
        return 0
    live = a.command if a.command else ("" if a.live else None)   # "" = auto-detect the console script
    try:
        rep = run_checks(a.path, live_command=live, live_timeout=a.timeout)
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.write:
        import os
        os.makedirs(a.write, exist_ok=True)
        open(os.path.join(a.write, "report.md"), "w", encoding="utf-8").write(to_markdown(rep) + "\n")
        open(os.path.join(a.write, "report.json"), "w", encoding="utf-8").write(to_json(rep) + "\n")
    print(to_json(rep) if a.json else to_markdown(rep) if a.markdown else to_text(rep, color=sys.stdout.isatty()))
    code = rep.exit_code(a.strict)
    if a.min_score and rep.score < a.min_score:
        print(f"score {rep.score} is below --min-score {a.min_score}", file=sys.stderr)
        code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
