"""The checks. Static ones never execute repository code."""
from __future__ import annotations

import ast
import re

from .model import Report, Result
from .scan import HINTS, Repo, load_repo

SECRET_PATTERNS = {
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "GitHub token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "OpenAI/Anthropic-style key": re.compile(r"\bsk-[A-Za-z0-9_\-]{32,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "Slack token": re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    "PyPI token": re.compile(r"pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_\-]{20,}"),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}
PLACEHOLDER = re.compile(r"EXAMPLE|FAKE|DUMMY|PLACEHOLDER|XXXX|0000|1234|YOUR[_-]?|CHANGE[_-]?ME", re.I)
SCAN_EXT = {".py", ".md", ".toml", ".json", ".yml", ".yaml", ".txt", ".ts", ".js", ".mjs", ".cfg", ".ini", ".sh", ".env"}

CHECK_INFO = {
    "repo.license": "LICENSE file present",
    "repo.readme": "README present with install and usage",
    "repo.readme_tools": "README names every tool",
    "repo.ci": "CI workflow runs tests",
    "repo.tests": "tests exist",
    "repo.tests_cover_tools": "every tool is named in a test",
    "repo.git_tag": "git tag matches the version (releases are what directories look for)",
    "py.metadata": "pyproject metadata complete",
    "py.entrypoint": "console-script entry point for the server",
    "py.main_guard": "server module can be started with python -m",
    "py.mcp_dep": "mcp dependency declared where default installs get it",
    "tools.found": "tools discovered statically",
    "tools.annotations": "all four annotation hints on every tool (static)",
    "sec.secrets": "no committed secrets",
    "sec.env_tracked": ".env is not tracked by git",
    "sec.exec": "no shell/eval/exec patterns to review",
    "glama.spec": "recommended Glama build spec",
    "live.handshake": "stdio initialize and tools/list succeed",
    "live.stdout_clean": "stdout carries only protocol messages",
    "live.descriptions": "every tool has a useful description",
    "live.annotations": "all four annotation hints on every tool (live)",
    "live.schemas": "every parameter is described",
    "live.names": "tool names are snake_case",
}


def _r(id: str, status: str, detail: str = "", fix: str = "", weight: int = 1) -> Result:
    return Result(id, CHECK_INFO[id], status, detail, fix, weight)


# ---- repo -----------------------------------------------------------------

def check_license(repo: Repo) -> list[Result]:
    names = {p.name.lower() for p in repo.files if p.parent == repo.root}
    if any(n.startswith(("license", "licence", "copying")) for n in names):
        return [_r("repo.license", "pass")]
    return [_r("repo.license", "fail", "no LICENSE file in the repo root",
               "Add a LICENSE (MIT or Apache-2.0 are the usual choices). Directories skip unlicensed servers.", 2)]


def check_readme(repo: Repo) -> list[Result]:
    if not repo.readme.strip():
        return [_r("repo.readme", "fail", "no README", "Add a README with install, a client config snippet and the tool list.", 2)]
    low = repo.readme.lower()
    missing = []
    if not any(k in low for k in ("install", "pip ", "npx ", "uvx ", "npm ")):
        missing.append("install instructions")
    if "mcpservers" not in low and "claude_desktop_config" not in low and '"command"' not in low:
        missing.append("an MCP client config snippet")
    if missing:
        return [_r("repo.readme", "warn", "README is missing " + " and ".join(missing),
                   'Add e.g. {"mcpServers": {"name": {"command": "your-server"}}}.')]
    return [_r("repo.readme", "pass")]


def check_readme_tools(repo: Repo) -> list[Result]:
    if not repo.tools:
        return [_r("repo.readme_tools", "skip", "no tools found statically")]
    missing = sorted({t.name for t in repo.tools if t.name not in repo.readme})
    if missing:
        return [_r("repo.readme_tools", "warn", "not mentioned in README: " + ", ".join(missing),
                   "List every tool with one line each. Registries and users read this first.")]
    return [_r("repo.readme_tools", "pass", f"{len({t.name for t in repo.tools})} tools documented")]


def check_ci(repo: Repo) -> list[Result]:
    wf = [p for p in repo.files if ".github/workflows" in p.as_posix() and p.suffix in (".yml", ".yaml")]
    if not wf:
        return [_r("repo.ci", "warn", "no .github/workflows", "Add a workflow that installs the package and runs the tests.")]
    if not any(re.search(r"pytest|npm (run )?test|vitest|jest|uv run", repo.read(p)) for p in wf):
        return [_r("repo.ci", "warn", "workflows exist but none appears to run tests")]
    return [_r("repo.ci", "pass")]


def check_tests(repo: Repo) -> list[Result]:
    n = len([p for p in repo.test_files if p.suffix == ".py" and "test" in p.name])
    n += len([p for p in repo.test_files if p.suffix in (".ts", ".js", ".mjs")])
    if n == 0:
        return [_r("repo.tests", "fail", "no test files found", "Add tests; start with one per tool.", 2)]
    return [_r("repo.tests", "pass", f"{n} test file(s)")]


def check_tests_cover_tools(repo: Repo) -> list[Result]:
    if not repo.tools:
        return [_r("repo.tests_cover_tools", "skip", "no tools found statically")]
    text = repo.tests_text
    untested = sorted({t.name for t in repo.tools if t.name not in text})
    names = {t.name for t in repo.tools}
    if untested:
        return [_r("repo.tests_cover_tools", "warn", f"{len(untested)}/{len(names)} tools not named in any test: " + ", ".join(untested),
                   "Add a test per tool. Scanners such as M8ven report tool test coverage.")]
    return [_r("repo.tests_cover_tools", "pass", f"all {len(names)} tools named in tests")]


def check_git_tag(repo: Repo) -> list[Result]:
    ver = repo.project.get("version")
    tags = repo.git("tag", "--list")
    if tags is None:
        return [_r("repo.git_tag", "skip", "not a git repo")]
    if not ver:
        return [_r("repo.git_tag", "skip", "no version in pyproject")]
    if {f"v{ver}", ver} & set(tags.split()):
        return [_r("repo.git_tag", "pass", f"tag for {ver} exists")]
    return [_r("repo.git_tag", "warn", f"no git tag v{ver}",
               f"git tag -a v{ver} -m '{ver}' && git push origin v{ver}, then create a GitHub release. Glama reported 'no releases' without one.")]


# ---- python packaging -----------------------------------------------------

def check_metadata(repo: Repo) -> list[Result]:
    p = repo.project
    if not p:
        return [_r("py.metadata", "skip", "no pyproject.toml [project] table (not a Python package?)")]
    fail = [k for k in ("name", "version", "description") if not p.get(k) and k not in p.get("dynamic", [])]
    warn = []
    if not (p.get("license") or p.get("license-files") or any("License" in c for c in p.get("classifiers", []))):
        warn.append("license")
    if not p.get("urls"):
        warn.append("urls")
    if not p.get("requires-python"):
        warn.append("requires-python")
    if not p.get("readme"):
        warn.append("readme")
    if not p.get("classifiers"):
        warn.append("classifiers")
    if fail:
        return [_r("py.metadata", "fail", "missing: " + ", ".join(fail), weight=2)]
    if warn:
        return [_r("py.metadata", "warn", "missing: " + ", ".join(warn), "These show on PyPI and in registries.")]
    return [_r("py.metadata", "pass")]


def _scripts(repo: Repo) -> dict[str, str]:
    return dict(repo.project.get("scripts", {}))


def mcp_script(repo: Repo) -> tuple[str, str] | None:
    """The console script most likely to start the MCP server."""
    s = _scripts(repo)
    if not s:
        return None
    if len(s) == 1:
        return next(iter(s.items()))

    def rank(item: tuple[str, str]) -> int:
        k, v = item[0].lower(), item[1].lower()
        if re.search(r"(^|[-_])mcp$", k) or "mcp_server" in v or "mcp.server" in v:
            return 0
        if "server" in k or "server" in v:
            return 1
        if "mcp" in k:
            return 2
        return 3

    return sorted(s.items(), key=rank)[0]


def check_entrypoint(repo: Repo) -> list[Result]:
    if not repo.project:
        return [_r("py.entrypoint", "skip", "no pyproject.toml [project] table")]
    ms = mcp_script(repo)
    if not ms:
        return [_r("py.entrypoint", "fail", "no [project.scripts] entry for the server",
                   'Add e.g. my-server = "my_pkg.server:main" so `uvx`/`pipx` and clients can launch it.', 2)]
    return [_r("py.entrypoint", "pass", f"{ms[0]} = {ms[1]}")]


def _module_file(repo: Repo, module: str):
    rel = module.replace(".", "/")
    for cand in (f"src/{rel}.py", f"{rel}.py", f"src/{rel}/__init__.py", f"{rel}/__init__.py"):
        p = repo.root / cand
        if p.exists():
            return p
    return None


def check_main_guard(repo: Repo) -> list[Result]:
    ms = mcp_script(repo)
    if not ms:
        return [_r("py.main_guard", "skip", "no entry point")]
    module = ms[1].split(":")[0]
    f = _module_file(repo, module)
    if f is None:
        return [_r("py.main_guard", "skip", f"module {module} not found in repo")]
    text = repo.read(f)
    if re.search(r"""__name__\s*==\s*['"]__main__['"]""", text):
        return [_r("py.main_guard", "pass", f"python -m {module} works")]
    return [_r("py.main_guard", "warn", f"{module} has no `if __name__ == \"__main__\"` guard",
               f"Add it (call main()). Then `python -m {module}` starts the server, which is the most robust launch command "
               "inside Docker-based scanners (Glama) because it does not depend on PATH.")]


def check_mcp_dep(repo: Repo) -> list[Result]:
    p = repo.project
    if not p:
        return [_r("py.mcp_dep", "skip", "no pyproject.toml [project] table")]
    core = " ".join(p.get("dependencies", []))
    extras = {k: " ".join(v) for k, v in p.get("optional-dependencies", {}).items()}
    if re.search(r"\b(mcp|fastmcp)\b", core):
        return [_r("py.mcp_dep", "pass", "mcp is a core dependency")]
    where = [k for k, v in extras.items() if re.search(r"\b(mcp|fastmcp)\b", v)]
    if where:
        return [_r("py.mcp_dep", "warn", f"mcp is only in the optional extra [{where[0]}]",
                   f"A plain `uv sync` or `pip install .` will not install it and the server will not start. "
                   f"Document `pip install \"{p.get('name', 'pkg')}[{where[0]}]\"` and set that in the Glama build steps, "
                   "or make mcp a core dependency if the server is the main product.")]
    return [_r("py.mcp_dep", "warn", "no mcp dependency declared", "Add mcp (or fastmcp) to dependencies.")]


# ---- tools ------------------------------------------------------------------

def check_tools_found(repo: Repo) -> list[Result]:
    if not repo.tools:
        return [_r("tools.found", "warn", "no `@x.tool` decorators found statically",
                   "If tools are registered dynamically or with the low-level API, run with --command for the live checks.")]
    names = sorted({t.name for t in repo.tools})
    return [_r("tools.found", "pass", f"{len(names)} tools: " + ", ".join(names))]


def check_annotations_static(repo: Repo) -> list[Result]:
    if not repo.tools:
        return [_r("tools.annotations", "skip", "no tools found statically")]
    py = [t for t in repo.tools if t.annotations != "unknown"]
    if not py:
        return [_r("tools.annotations", "info", "TypeScript tools: annotations are checked in live mode (--command)")]
    missing = [t for t in py if t.annotations == "missing"]
    partial = [t for t in py if t.annotations.startswith("partial")]
    dynamic = [t for t in py if t.annotations == "dynamic"]
    fix = ("Pass annotations={readOnlyHint, destructiveHint, idempotentHint, openWorldHint} with explicit booleans on every "
           "@mcp.tool(...). Some directories reject tools where any hint is missing.")
    if missing or partial:
        bits = [f"{t.name} ({t.file}:{t.line}) missing" + (" " + t.annotations.split(":", 1)[1] if t.annotations.startswith("partial") else " all four")
                for t in missing + partial]
        return [_r("tools.annotations", "fail", "; ".join(bits), fix, 3)]
    if dynamic:
        return [_r("tools.annotations", "info", f"{len(dynamic)} tool(s) build annotations dynamically; verified by the live check (--command)")]
    return [_r("tools.annotations", "pass", f"all four hints on all {len(py)} tools", weight=3)]


# ---- security -----------------------------------------------------------------

def check_secrets(repo: Repo) -> list[Result]:
    hits = []
    for p in repo.files:
        if p.suffix not in SCAN_EXT and p.name != ".env":
            continue
        try:
            if p.stat().st_size > 1_000_000:
                continue
        except OSError:
            continue
        for i, line in enumerate(repo.read(p).splitlines(), 1):
            for label, pat in SECRET_PATTERNS.items():
                m = pat.search(line)
                if m and not PLACEHOLDER.search(m.group(0)):
                    hits.append(f"{label} in {repo.rel(p)}:{i}")
    if hits:
        return [_r("sec.secrets", "fail", "; ".join(hits[:6]) + (f" (+{len(hits) - 6} more)" if len(hits) > 6 else ""),
                   "Rotate the key now, then remove it from the repo and from git history.", 3)]
    return [_r("sec.secrets", "pass", "no known key patterns found", weight=3)]


def check_env_tracked(repo: Repo) -> list[Result]:
    out = repo.git("ls-files", ".env", "*.pem", "*.key")
    if out is None:
        return [_r("sec.env_tracked", "skip", "not a git repo")]
    tracked = [x for x in out.split() if x]
    if tracked:
        return [_r("sec.env_tracked", "fail", "tracked: " + ", ".join(tracked), "git rm --cached them and add to .gitignore; rotate anything inside.", 2)]
    return [_r("sec.env_tracked", "pass")]


def check_exec(repo: Repo) -> list[Result]:
    flags = []
    for p in repo.py_files:
        if p in repo.test_files:
            continue
        try:
            tree = ast.parse(repo.read(p))
        except (SyntaxError, ValueError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                fn = n.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
                if name in ("eval", "exec"):
                    flags.append(f"{name}() at {repo.rel(p)}:{n.lineno}")
                elif name == "system" and isinstance(fn, ast.Attribute) and getattr(fn.value, "id", "") == "os":
                    flags.append(f"os.system at {repo.rel(p)}:{n.lineno}")
                elif any(k.arg == "shell" and isinstance(k.value, ast.Constant) and k.value.value is True for k in n.keywords):
                    flags.append(f"shell=True at {repo.rel(p)}:{n.lineno}")
    if flags:
        return [_r("sec.exec", "warn", "; ".join(flags[:6]), "If tool arguments can reach these, a prompt-injected client can run commands. Validate, or avoid the shell.")]
    return [_r("sec.exec", "pass")]


# ---- glama --------------------------------------------------------------------

def check_glama(repo: Repo) -> list[Result]:
    p = repo.project
    ms = mcp_script(repo)
    if not p or not ms:
        return [_r("glama.spec", "skip", "needs a pyproject.toml with a console script")]
    name, ver = p.get("name", "pkg"), p.get("version", "")
    extras = [k for k, v in p.get("optional-dependencies", {}).items() if re.search(r"\b(mcp|fastmcp)\b", " ".join(v))]
    spec = f"{name}[{extras[0]}]" if extras and not re.search(r"\b(mcp|fastmcp)\b", " ".join(p.get("dependencies", []))) else name
    pin = f"=={ver}" if ver else ""
    module = ms[1].split(":")[0]
    guard = _module_file(repo, module)
    use_module = bool(guard and re.search(r"""__name__\s*==\s*['"]__main__['"]""", repo.read(guard)))
    cmd = ["mcp-proxy", "--", "python", "-m", module] if use_module else ["mcp-proxy", "--", ms[0]]
    steps = [f"uv pip install --python /usr/local/bin/python --break-system-packages '{spec}{pin}'",
             f"python -c 'import {module.split('.')[0]}'"]
    detail = ("Glama Admin > Dockerfile (needs the version published on PyPI):\n"
              f"  Build steps: {steps}\n  CMD arguments: {cmd}\n"
              "  Add apt-get steps first if the server needs system tools (ffmpeg, fonts...). Use Build, then Build & Release.")
    return [_r("glama.spec", "info", detail,
               "Glama's default `uv sync` + `versereel-mcp`-style command fails when the entry point is not on PATH or the extra is missing.")]


CHECKS = [check_license, check_readme, check_tools_found, check_readme_tools, check_ci, check_tests,
          check_tests_cover_tools, check_git_tag, check_metadata, check_entrypoint, check_main_guard,
          check_mcp_dep, check_annotations_static, check_secrets, check_env_tracked, check_exec, check_glama]


def run_checks(path: str, live_command: str | None = None, live_timeout: float = 20.0) -> Report:
    repo = load_repo(path)
    report = Report(path=str(repo.root))
    for fn in CHECKS:
        report.results.extend(fn(repo))
    if live_command is not None:
        from .live import live_results
        report.results.extend(live_results(repo, live_command, live_timeout))
    return report
