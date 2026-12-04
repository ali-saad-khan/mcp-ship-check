"""Render a Report as text, markdown or JSON."""
from __future__ import annotations

import json

from .model import Report

_ICON = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "info": "INFO", "skip": "SKIP"}
_COLOR = {"pass": "32", "warn": "33", "fail": "31", "info": "36", "skip": "90"}
_MD = {"pass": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️", "skip": "⏭️"}


def to_text(rep: Report, color: bool = False) -> str:
    def c(s: str, code: str) -> str:
        return f"\033[{code}m{s}\033[0m" if color else s
    lines = [f"mcp-ship-check  {rep.path}", ""]
    for r in rep.results:
        lines.append(f"{c(_ICON[r.status], _COLOR[r.status])}  {r.title}")
        if r.detail and r.status != "pass":
            for d in r.detail.splitlines():
                lines.append(f"      {d}")
        elif r.detail and r.status == "pass":
            lines.append(f"      {r.detail}")
        if r.fix and r.status in ("warn", "fail"):
            lines.append(f"      fix: {r.fix}")
    n = {s: rep.count(s) for s in ("pass", "warn", "fail")}
    lines += ["", f"score {rep.score}/100 (grade {rep.grade})  {n['pass']} pass, {n['warn']} warn, {n['fail']} fail"]
    return "\n".join(lines)


def to_markdown(rep: Report) -> str:
    lines = [f"## mcp-ship-check: {rep.score}/100 (grade {rep.grade})", "",
             "| | Check | Detail |", "|---|---|---|"]
    for r in rep.results:
        d = (r.detail or "").replace("\n", "<br>").replace("|", "\\|")
        lines.append(f"| {_MD[r.status]} | {r.title} | {d} |")
    fixes = [r for r in rep.results if r.fix and r.status in ("warn", "fail")]
    if fixes:
        lines += ["", "### Fixes", ""]
        lines += [f"- **{r.title}**: {r.fix}" for r in fixes]
    return "\n".join(lines)


def to_json(rep: Report) -> str:
    return json.dumps(rep.as_dict(), indent=2)
