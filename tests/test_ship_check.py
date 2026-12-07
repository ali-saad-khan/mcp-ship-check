import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from mcp_ship_check import run_checks
from mcp_ship_check.cli import main
from mcp_ship_check.live import run_live
from mcp_ship_check.model import Report, Result
from mcp_ship_check.scan import load_repo

FAKE_KEY = "AKIA" + "QRSTUVWXYZ" + "ABCDEF"   # shaped like a key; built in two parts so scanners ignore this file

GOOD_SERVER = '''
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("demo")
H = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}

@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False})
def echo(text: str) -> str:
    """Echo the text back to the caller unchanged."""
    return text

def main():
    mcp.run()

if __name__ == "__main__":
    main()
'''

BAD_SERVER = '''
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("demo")

@mcp.tool()
def doThing(x: str) -> str:
    return x

@mcp.tool(annotations={"readOnlyHint": True})
def half(x: str) -> str:
    """Half annotated."""
    return x
'''

PYPROJECT = '''
[project]
name = "demo-mcp"
version = "0.1.0"
description = "demo"
readme = "README.md"
license = {text = "MIT"}
requires-python = ">=3.10"
classifiers = ["Programming Language :: Python :: 3"]
dependencies = ["mcp>=1.2"]
[project.urls]
Homepage = "https://example.com"
[project.scripts]
demo-mcp = "demo.server:main"
'''


def make_repo(root: Path, server: str, *, tests=True, license=True, secret=False):
    (root / "src" / "demo").mkdir(parents=True)
    (root / "src" / "demo" / "server.py").write_text(server)
    (root / "pyproject.toml").write_text(PYPROJECT)
    (root / "README.md").write_text('# demo\n\npip install demo-mcp\n\n```json\n{"mcpServers": {"demo": {"command": "demo-mcp"}}}\n```\n\n- echo: echoes\n')
    if license:
        (root / "LICENSE").write_text("MIT License")
    if tests:
        (root / "tests").mkdir()
        (root / "tests" / "test_demo.py").write_text("def test_echo():\n    assert 'echo'\n")
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / ".github" / "workflows" / "t.yml").write_text("steps:\n  - run: pytest\n")
    if secret:
        (root / "config.py").write_text('KEY = "' + FAKE_KEY + '"\n')
    return root


def by_id(rep: Report) -> dict[str, Result]:
    return {r.id: r for r in rep.results}


def test_good_repo_passes_static(tmp_path):
    rep = run_checks(str(make_repo(tmp_path, GOOD_SERVER)))
    r = by_id(rep)
    assert r["tools.annotations"].status == "pass"
    assert r["repo.tests_cover_tools"].status == "pass"
    assert r["py.main_guard"].status == "pass"
    assert r["py.mcp_dep"].status == "pass"
    assert rep.count("fail") == 0
    assert rep.exit_code() == 0


def test_missing_annotations_and_tests_fail(tmp_path):
    rep = run_checks(str(make_repo(tmp_path, BAD_SERVER, tests=False, license=False)))
    r = by_id(rep)
    assert r["tools.annotations"].status == "fail"
    assert "doThing" in r["tools.annotations"].detail and "half" in r["tools.annotations"].detail
    assert r["repo.license"].status == "fail"
    assert r["repo.tests"].status == "fail"
    assert rep.exit_code() == 1


def test_secret_detected_and_redacted(tmp_path):
    rep = run_checks(str(make_repo(tmp_path, GOOD_SERVER, secret=True)))
    r = by_id(rep)["sec.secrets"]
    assert r.status == "fail" and "config.py:1" in r.detail
    assert FAKE_KEY not in r.detail      # never echo the secret


def test_mcp_only_in_extra_warns(tmp_path):
    repo = make_repo(tmp_path, GOOD_SERVER)
    (repo / "pyproject.toml").write_text(PYPROJECT.replace('dependencies = ["mcp>=1.2"]', '[project.optional-dependencies]\nmcp = ["mcp>=1.2"]'))
    r = by_id(run_checks(str(repo)))
    assert r["py.mcp_dep"].status == "warn"
    assert "[mcp]" in r["glama.spec"].detail


def test_entrypoint_prefers_the_server_script(tmp_path):
    repo = make_repo(tmp_path, GOOD_SERVER)
    (repo / "pyproject.toml").write_text(PYPROJECT.replace('demo-mcp = "demo.server:main"', 'demo = "demo.cli:main"\ndemo-mcp = "demo.server:main"'))
    assert "demo-mcp" in by_id(run_checks(str(repo)))["py.entrypoint"].detail


def test_ts_tools_found(tmp_path):
    (tmp_path / "index.ts").write_text('server.tool("hello_world", {}, async () => ({}));\nserver.registerTool("other", {}, f);')
    repo = load_repo(tmp_path)
    assert {t.name for t in repo.tools} == {"hello_world", "other"}


def test_documented_placeholder_keys_are_not_flagged(tmp_path):
    repo = make_repo(tmp_path, GOOD_SERVER)
    (repo / "docs.md").write_text("Example: AKIAIOSFODNN7EXAMPLE and sk-" + "x" * 40 + "\n")
    assert by_id(run_checks(str(repo)))["sec.secrets"].status == "pass"


def test_exec_patterns_flagged(tmp_path):
    repo = make_repo(tmp_path, GOOD_SERVER)
    (repo / "src" / "demo" / "run.py").write_text("import subprocess\nsubprocess.run('ls', shell=True)\neval('1')\n")
    r = by_id(run_checks(str(repo)))["sec.exec"]
    assert r.status == "warn" and "shell=True" in r.detail and "eval()" in r.detail


def test_report_scoring_and_formats():
    rep = Report("x", [Result("a", "A", "pass"), Result("b", "B", "warn"), Result("c", "C", "fail"), Result("d", "D", "info")])
    assert rep.score == 50 and rep.grade == "D"
    assert rep.exit_code() == 1
    assert Report("x", [Result("a", "A", "warn")]).exit_code(strict=True) == 1
    assert Report("x", [Result("a", "A", "warn")]).exit_code() == 0


def test_cli_json_markdown_list(tmp_path, capsys):
    repo = make_repo(tmp_path, GOOD_SERVER)
    assert main([str(repo), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["grade"] in "ABCD" and data["results"]
    main([str(repo), "--markdown"])
    assert capsys.readouterr().out.startswith("## mcp-ship-check")
    assert main(["--list-checks"]) == 0
    assert "tools.annotations" in capsys.readouterr().out
    assert main([str(tmp_path / "missing")]) == 2


# ---- live ------------------------------------------------------------------

FAKE = textwrap.dedent('''
    import json, sys
    mode = sys.argv[1]
    if mode == "noise":
        print("hello from print")
    for line in sys.stdin:
        m = json.loads(line)
        if "id" not in m:
            continue
        if m["method"] == "initialize":
            res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}
        else:
            ann = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
            tools = [{"name": "good_tool", "description": "A perfectly good and well described tool.", "annotations": ann,
                      "inputSchema": {"type": "object", "properties": {"q": {"type": "string", "description": "query"}}}},
                     {"name": "BadName", "description": "x", "inputSchema": {"type": "object", "properties": {"z": {"type": "string"}}}}]
            res = {"tools": tools}
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": res}), flush=True)
''')


@pytest.fixture
def fake(tmp_path):
    p = tmp_path / "fake.py"
    p.write_text(FAKE)
    return p


def test_live_handshake_and_tool_quality(tmp_path, fake):
    rep = run_live([sys.executable, str(fake), "ok"], tmp_path, timeout=10)
    assert rep.ok and [t["name"] for t in rep.tools] == ["good_tool", "BadName"]
    assert rep.server_info["name"] == "fake" and not rep.noise


def test_live_results_flag_problems(tmp_path, fake):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    rep = run_checks(str(repo), live_command=f"{sys.executable} {fake} ok", live_timeout=10)
    r = by_id(rep)
    assert r["live.handshake"].status == "pass"
    assert r["live.annotations"].status == "fail" and "BadName" in r["live.annotations"].detail
    assert r["live.descriptions"].status == "warn"
    assert r["live.schemas"].status == "warn"
    assert r["live.names"].status == "warn"


def test_live_detects_stdout_noise(tmp_path, fake):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    r = by_id(run_checks(str(repo), live_command=f"{sys.executable} {fake} noise", live_timeout=10))
    assert r["live.stdout_clean"].status == "fail"


def test_live_failure_reports_stderr(tmp_path):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    bad = tmp_path / "bad.py"
    bad.write_text("import sys\nsys.stderr.write('ModuleNotFoundError: boom')\nsys.exit(1)\n")
    r = by_id(run_checks(str(repo), live_command=f"{sys.executable} {bad}", live_timeout=5))["live.handshake"]
    assert r.status == "fail" and "boom" in r.detail


def test_live_missing_command(tmp_path):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    r = by_id(run_checks(str(repo), live_command="definitely-not-a-command-xyz", live_timeout=3))["live.handshake"]
    assert r.status == "fail" and "could not start" in r.detail


# ---- MCP server dogfood ------------------------------------------------------

def test_own_mcp_server_has_all_hints_and_param_docs():
    pytest.importorskip("mcp")
    r = by_id(run_checks(str(Path(__file__).resolve().parents[1]), live_command=f"{sys.executable} -m mcp_ship_check.mcp_server", live_timeout=30))
    assert r["live.handshake"].status == "pass"
    assert r["live.annotations"].status == "pass"
    assert r["live.schemas"].status == "pass"
    assert r["tools.annotations"].status in ("pass", "info")


def test_every_tool_of_own_server_is_registered_and_callable(tmp_path):
    """Names the tools on purpose: check_repo, check_live, list_checks."""
    pytest.importorskip("mcp")
    import asyncio
    from mcp_ship_check.mcp_server import build_server
    srv = build_server()

    def call(name, args):
        r = srv.call_tool(name, args)
        return asyncio.run(r) if asyncio.iscoroutine(r) else r

    lister = getattr(srv, "list_tools", None) or srv._tool_manager.list_tools
    tools = lister()
    tools = asyncio.run(tools) if asyncio.iscoroutine(tools) else tools
    assert {t.name for t in tools} == {"check_repo", "check_live", "list_checks"}
    assert call("list_checks", {}) is not None
    assert call("check_repo", {"path": str(make_repo(tmp_path, GOOD_SERVER))}) is not None
    assert call("check_live", {"path": str(make_repo(tmp_path / "b", GOOD_SERVER)), "command": "definitely-not-a-command-xyz", "timeout": 2}) is not None


def test_cli_min_score_gate(tmp_path, capsys):
    repo = make_repo(tmp_path, GOOD_SERVER)
    assert main([str(repo), "--min-score", "1"]) == 0
    capsys.readouterr()
    assert main([str(repo), "--min-score", "100"]) == 0            # the fixture repo scores a perfect 100
    capsys.readouterr()
    assert main([str(repo), "--min-score", "101"]) == 1            # a bar above the score fails even with no FAIL results
    assert "below --min-score 101" in capsys.readouterr().err
    bad = make_repo(tmp_path / "bad", BAD_SERVER, tests=False, license=False)
    assert main([str(bad), "--min-score", "1"]) == 1               # FAILs still fail on their own
