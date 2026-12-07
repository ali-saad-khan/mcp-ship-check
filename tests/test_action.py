import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from test_ship_check import BAD_SERVER, GOOD_SERVER, make_repo

ROOT = Path(__file__).resolve().parents[1]
RUN, COMMENT = ROOT / "action" / "run.sh", ROOT / "action" / "comment.sh"
pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("jq")), reason="needs bash and jq")


def env_with(tmp_path, **extra):
    out = tmp_path / "gh_output"
    out.write_text("")
    # make `mcp-ship-check` and `python` resolve to this interpreter's environment
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    shim = bindir / "mcp-ship-check"
    shim.write_text(f"#!/bin/sh\nexec {sys.executable} -m mcp_ship_check.cli \"$@\"\n")
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    py = bindir / "python"
    py.write_text(f"#!/bin/sh\nexec {sys.executable} \"$@\"\n")
    py.chmod(py.stat().st_mode | stat.S_IEXEC)
    e = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
         "REPORT_DIR": str(tmp_path / "report"), **extra}
    return e, out


def outputs(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


def test_run_good_repo_sets_outputs_and_summary(tmp_path):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    e, out = env_with(tmp_path, INPUT_PATH=str(repo), INPUT_STRICT="false", INPUT_MIN_SCORE="0", INPUT_COMMAND="")
    assert subprocess.run(["bash", str(RUN)], env=e, capture_output=True, text=True).returncode == 0     # run.sh never fails by itself
    o = outputs(out)
    assert o["exit_code"] == "0" and o["grade"] == "A" and int(o["score"]) >= 90 and o["failures"] == "0"
    assert "mcp-ship-check" in (tmp_path / "summary.md").read_text()
    assert (tmp_path / "report" / "report.json").exists() and (tmp_path / "report" / "report.md").exists()


def test_run_bad_repo_reports_nonzero_exit_code(tmp_path):
    repo = make_repo(tmp_path / "r", BAD_SERVER, tests=False, license=False)
    e, out = env_with(tmp_path, INPUT_PATH=str(repo), INPUT_STRICT="false", INPUT_MIN_SCORE="0", INPUT_COMMAND="")
    subprocess.run(["bash", str(RUN)], env=e, capture_output=True, text=True)
    o = outputs(out)
    assert o["exit_code"] == "1" and int(o["failures"]) >= 2 and o["grade"] in ("C", "D")


def test_run_min_score_gate(tmp_path):
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    e, out = env_with(tmp_path, INPUT_PATH=str(repo), INPUT_MIN_SCORE="101", INPUT_STRICT="false", INPUT_COMMAND="")
    subprocess.run(["bash", str(RUN)], env=e, capture_output=True, text=True)
    assert outputs(out)["exit_code"] == "1"


def test_inputs_are_never_executed_as_shell(tmp_path):
    marker = tmp_path / "pwned"
    repo = make_repo(tmp_path / "r", GOOD_SERVER)
    e, out = env_with(tmp_path, INPUT_PATH=str(repo), INPUT_MIN_SCORE="0", INPUT_STRICT="false", INPUT_COMMAND=f"true; touch {marker}")
    subprocess.run(["bash", str(RUN)], env=e, capture_output=True, text=True, timeout=60)
    assert not marker.exists()          # the command is passed to the checker as one argument, never evaluated by the shell


# --- comment.sh with a fake gh ----------------------------------------------------------------------------

def fake_gh(tmp_path, existing_id=""):
    log = tmp_path / "gh.log"
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir(exist_ok=True)
    gh.write_text(f"""#!/bin/sh
echo "$@" >> {log}
case "$*" in
  *"--paginate"*) [ -n "{existing_id}" ] && echo "{existing_id}"; exit 0;;
esac
exit 0
""")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    return log


def comment_env(tmp_path, fork=False, existing_id=""):
    (tmp_path / "report").mkdir(exist_ok=True)
    (tmp_path / "report" / "report.md").write_text("## mcp-ship-check: 100/100 (grade A)\n")
    ev = tmp_path / "event.json"
    ev.write_text(json.dumps({"pull_request": {"number": 7, "head": {"repo": {"fork": fork}}}}))
    log = fake_gh(tmp_path, existing_id)
    return {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "GITHUB_EVENT_PATH": str(ev), "GITHUB_REPOSITORY": "o/r",
            "REPORT_DIR": str(tmp_path / "report"), "GH_TOKEN": "x"}, log


def test_comment_created_when_none_exists(tmp_path):
    e, log = comment_env(tmp_path)
    assert subprocess.run(["bash", str(COMMENT)], env=e, capture_output=True, text=True).returncode == 0
    calls = log.read_text()
    assert "-X POST repos/o/r/issues/7/comments" in calls and "PATCH" not in calls
    assert "<!-- mcp-ship-check -->" in calls


def test_comment_updated_in_place_when_marker_exists(tmp_path):
    e, log = comment_env(tmp_path, existing_id="555")
    subprocess.run(["bash", str(COMMENT)], env=e, capture_output=True, text=True)
    calls = log.read_text()
    assert "-X PATCH repos/o/r/issues/comments/555" in calls and "-X POST" not in calls


def test_fork_pull_requests_skip_the_comment(tmp_path):
    e, log = comment_env(tmp_path, fork=True)
    r = subprocess.run(["bash", str(COMMENT)], env=e, capture_output=True, text=True)
    assert r.returncode == 0 and "fork" in r.stdout
    assert not log.exists() or log.read_text() == ""
