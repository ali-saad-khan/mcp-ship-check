"""Live check: start the server over stdio and speak raw MCP JSON-RPC to it.

Pure standard library, so it works with any MCP SDK version. This executes the given command:
only run it on code you trust.
"""
from __future__ import annotations

import json
import os
import queue
import re
import shlex
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .checks import CHECK_INFO, mcp_script, _r
from .model import Result
from .scan import HINTS, Repo

PROTOCOL = "2025-06-18"


@dataclass
class LiveReport:
    ok: bool = False
    error: str = ""
    ready_seconds: float = 0.0
    server_info: dict = field(default_factory=dict)
    tools: list[dict] = field(default_factory=list)
    noise: list[str] = field(default_factory=list)
    stderr_tail: str = ""


def _resolve(repo_root: Path, command: str) -> list[str]:
    argv = shlex.split(command)
    if not argv:
        raise ValueError("empty command")
    for d in (repo_root / ".venv" / "bin", repo_root / ".venv" / "Scripts"):
        cand = d / argv[0]
        if cand.exists():
            argv[0] = str(cand)
            break
    return argv


def run_live(argv: list[str], cwd: Path, timeout: float = 20.0) -> LiveReport:
    rep = LiveReport()
    try:
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, bufsize=1, env={**os.environ, "PYTHONUNBUFFERED": "1"})
    except OSError as e:
        rep.error = f"could not start {argv[0]!r}: {e}"
        return rep
    out_q: queue.Queue[str | None] = queue.Queue()
    err_buf: list[str] = []

    def pump_out():
        for line in proc.stdout:  # type: ignore[union-attr]
            out_q.put(line)
        out_q.put(None)

    def pump_err():
        for line in proc.stderr:  # type: ignore[union-attr]
            err_buf.append(line)
            del err_buf[:-40]

    threading.Thread(target=pump_out, daemon=True).start()
    threading.Thread(target=pump_err, daemon=True).start()

    def send(obj: dict) -> None:
        proc.stdin.write(json.dumps(obj) + "\n")  # type: ignore[union-attr]
        proc.stdin.flush()  # type: ignore[union-attr]

    def recv(want_id: int, deadline: float) -> dict | None:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                line = out_q.get(timeout=left)
            except queue.Empty:
                return None
            if line is None:
                return None
            s = line.strip()
            if not s:
                continue
            try:
                msg = json.loads(s)
            except json.JSONDecodeError:
                rep.noise.append(s[:120])
                continue
            if isinstance(msg, dict) and msg.get("id") == want_id and "method" not in msg:
                return msg

    try:
        t0 = time.monotonic()
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": PROTOCOL, "capabilities": {},
                         "clientInfo": {"name": "mcp-ship-check", "version": "0.1"}}})
        init = recv(1, t0 + timeout)
        if init is None:
            rep.error = ("no initialize response" + (" (process exited)" if proc.poll() is not None else f" within {timeout:.0f}s"))
            return rep
        if "error" in init:
            rep.error = f"initialize error: {init['error']}"
            return rep
        rep.ready_seconds = round(time.monotonic() - t0, 2)
        rep.server_info = init.get("result", {}).get("serverInfo", {})
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        cursor = None
        for i in range(10):
            params = {"cursor": cursor} if cursor else {}
            send({"jsonrpc": "2.0", "id": 2 + i, "method": "tools/list", "params": params})
            resp = recv(2 + i, time.monotonic() + timeout)
            if resp is None or "error" in resp:
                rep.error = f"tools/list failed: {resp.get('error') if resp else 'no response'}"
                return rep
            res = resp.get("result", {})
            rep.tools.extend(res.get("tools", []))
            cursor = res.get("nextCursor")
            if not cursor:
                break
        rep.ok = True
        return rep
    except (BrokenPipeError, OSError) as e:
        rep.error = f"pipe error: {e}"
        return rep
    finally:
        try:
            proc.stdin.close()  # type: ignore[union-attr]
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.05)
        rep.stderr_tail = "".join(err_buf)[-600:]


def live_results(repo: Repo, command: str | None, timeout: float = 20.0) -> list[Result]:
    if not command:
        ms = mcp_script(repo)
        if not ms:
            return [_r("live.handshake", "fail", "no --command given and no console script found", "Pass --command 'your-server'.", 3)]
        command = ms[0]
    try:
        argv = _resolve(repo.root, command)
    except ValueError as e:
        return [_r("live.handshake", "fail", str(e), weight=3)]
    rep = run_live(argv, repo.root, timeout)
    if not rep.ok:
        hint = ("Run the command by hand. Typical causes: the mcp extra is not installed, an import error, "
                "or the server prints to stdout before the handshake.")
        tail = f" stderr: {rep.stderr_tail.strip()[-300:]}" if rep.stderr_tail.strip() else ""
        return [_r("live.handshake", "fail", rep.error + tail, hint, 3)]
    out = [_r("live.handshake", "pass" if rep.ready_seconds <= 10 else "warn",
              f"ready in {rep.ready_seconds}s; {rep.server_info.get('name', '?')} {rep.server_info.get('version', '')}; {len(rep.tools)} tools",
              "" if rep.ready_seconds <= 10 else "Slow start-up: scanners and clients time out. Lazy-import heavy modules.", 3)]
    if rep.noise:
        out.append(_r("live.stdout_clean", "fail", f"{len(rep.noise)} non-protocol line(s) on stdout, e.g. {rep.noise[0]!r}",
                      "print() to stdout corrupts the stdio protocol. Log to stderr.", 2))
    else:
        out.append(_r("live.stdout_clean", "pass"))
    tools = rep.tools
    if not tools:
        out.append(_r("live.descriptions", "warn", "server lists no tools"))
        return out
    short = [t["name"] for t in tools if len((t.get("description") or "").strip()) < 25]
    out.append(_r("live.descriptions", "warn" if short else "pass",
                  ("short or missing description: " + ", ".join(short)) if short else f"all {len(tools)} described",
                  "Describe what each tool does and when to use it, in one or two sentences. Models pick tools from this text.", 2))
    bad = []
    for t in tools:
        a = t.get("annotations") or {}
        miss = [h for h in HINTS if not isinstance(a.get(h), bool)]
        if miss:
            bad.append(f"{t['name']} ({', '.join(miss)})")
    out.append(_r("live.annotations", "fail" if bad else "pass",
                  ("missing hints: " + "; ".join(bad)) if bad else f"all four hints on all {len(tools)} tools",
                  "Set all four hints to explicit true/false.", 3))
    undescribed = []
    for t in tools:
        props = (t.get("inputSchema") or {}).get("properties", {})
        for k, v in props.items():
            if isinstance(v, dict) and not (v.get("description") or "").strip():
                undescribed.append(f"{t['name']}.{k}")
    total = sum(len((t.get("inputSchema") or {}).get("properties", {})) for t in tools)
    out.append(_r("live.schemas", "warn" if undescribed else "pass",
                  (f"{len(undescribed)}/{total} parameters have no description, e.g. " + ", ".join(undescribed[:4])) if undescribed else f"all {total} parameters described",
                  "Add a description to each parameter (Field(description=...) or docstring Args). Quality scores read this."))
    nonsnake = [t["name"] for t in tools if not re.fullmatch(r"[a-z][a-z0-9_]*", t["name"])]
    out.append(_r("live.names", "warn" if nonsnake else "pass", ("not snake_case: " + ", ".join(nonsnake)) if nonsnake else ""))
    return out
