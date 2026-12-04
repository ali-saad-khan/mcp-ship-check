"""Read a repository without executing any of its code."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

IGNORE_DIRS = {".git", ".venv", "venv", "env", "node_modules", "dist", "build", "__pycache__",
               ".tox", ".mypy_cache", ".pytest_cache", "site-packages", ".ruff_cache"}
HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
_SNAKE = {"read_only_hint": "readOnlyHint", "destructive_hint": "destructiveHint",
          "idempotent_hint": "idempotentHint", "open_world_hint": "openWorldHint"}
TEXT_EXT = {".py", ".md", ".toml", ".json", ".yml", ".yaml", ".txt", ".ts", ".js", ".mjs", ".cfg", ".ini",
            ".sh", ".env", ".rst"}


@dataclass
class ToolDecl:
    name: str
    file: str
    line: int
    annotations: str   # ok | missing | dynamic | unknown | partial:<names>


@dataclass
class Repo:
    root: Path
    pyproject: dict = field(default_factory=dict)
    readme: str = ""
    files: list[Path] = field(default_factory=list)
    py_files: list[Path] = field(default_factory=list)
    test_files: list[Path] = field(default_factory=list)
    tools: list[ToolDecl] = field(default_factory=list)

    @property
    def project(self) -> dict:
        return self.pyproject.get("project", {})

    def rel(self, p: Path) -> str:
        return str(p.relative_to(self.root))

    def read(self, p: Path) -> str:
        try:
            return p.read_text(errors="ignore")
        except OSError:
            return ""

    @property
    def tests_text(self) -> str:
        return "\n".join(self.read(p) for p in self.test_files)

    def git(self, *args: str) -> str | None:
        try:
            r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None


def _walk(root: Path) -> list[Path]:
    out: list[Path] = []
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in IGNORE_DIRS and not x.endswith(".egg-info")]
        for n in names:
            out.append(Path(d) / n)
            if len(out) > 20000:
                return out
    return out


def _is_test(root: Path, p: Path) -> bool:
    parts = p.relative_to(root).parts
    return "tests" in parts[:-1] or "test" in parts[:-1] or p.name.startswith("test_") or p.name.endswith("_test.py")


def _norm_ann_keys(keys: set[str]) -> set[str]:
    return {_SNAKE.get(k, k) for k in keys}


def _ann_state(kw: dict[str, ast.expr]) -> str:
    if "annotations" not in kw:
        return "missing"
    v = kw["annotations"]
    keys: set[str] | None = None
    if isinstance(v, ast.Dict):
        keys = {k.value for k in v.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        vals_ok = all(isinstance(x, ast.Constant) and isinstance(x.value, bool) for x in v.values)
        if not vals_ok:
            return "dynamic"
    elif isinstance(v, ast.Call):
        fn = v.func.attr if isinstance(v.func, ast.Attribute) else getattr(v.func, "id", "")
        if fn == "ToolAnnotations":
            keys = {k.arg for k in v.keywords if k.arg}
            if not all(isinstance(k.value, ast.Constant) and isinstance(k.value.value, bool)
                       for k in v.keywords if k.arg in set(_SNAKE) | set(HINTS)):
                return "dynamic"
    if keys is None:
        return "dynamic"
    missing = [h for h in HINTS if h not in _norm_ann_keys(keys)]
    return "ok" if not missing else "partial:" + ",".join(missing)


def _scan_python(files: list[Path], root: Path) -> list[ToolDecl]:
    tools: list[ToolDecl] = []
    for f in files:
        try:
            tree = ast.parse(f.read_text(errors="ignore"))
        except (SyntaxError, ValueError, OSError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                call = dec if isinstance(dec, ast.Call) else None
                target = dec.func if call else dec
                if isinstance(target, ast.Attribute) and target.attr == "tool":
                    kw = {k.arg: k.value for k in call.keywords if k.arg} if call else {}
                    nm = kw.get("name")
                    name = nm.value if isinstance(nm, ast.Constant) and isinstance(nm.value, str) else node.name
                    tools.append(ToolDecl(name, str(f.relative_to(root)), node.lineno, _ann_state(kw)))
    return tools


_TS_TOOL = re.compile(r"""\b(?:server|mcp|app)\.(?:tool|registerTool)\(\s*['"`]([A-Za-z0-9_\-]+)['"`]""")


def _scan_ts(files: list[Path], root: Path) -> list[ToolDecl]:
    out: list[ToolDecl] = []
    for f in files:
        if f.suffix not in (".ts", ".js", ".mjs"):
            continue
        text = f.read_text(errors="ignore")
        for m in _TS_TOOL.finditer(text):
            out.append(ToolDecl(m.group(1), str(f.relative_to(root)), text[:m.start()].count("\n") + 1, "unknown"))
    return out


def load_repo(path: str | Path) -> Repo:
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"not a directory: {root}")
    repo = Repo(root=root)
    pp = root / "pyproject.toml"
    if pp.exists():
        try:
            repo.pyproject = tomllib.loads(pp.read_text())
        except tomllib.TOMLDecodeError:
            repo.pyproject = {}
    for name in ("README.md", "readme.md", "README.rst", "README.txt", "README"):
        if (root / name).exists():
            repo.readme = (root / name).read_text(errors="ignore")
            break
    repo.files = _walk(root)
    repo.py_files = [p for p in repo.files if p.suffix == ".py"]
    repo.test_files = [p for p in repo.files if p.suffix in (".py", ".ts", ".js", ".mjs") and _is_test(root, p)]
    src = [p for p in repo.files if not _is_test(root, p)]
    repo.tools = _scan_python([p for p in src if p.suffix == ".py"], root) + _scan_ts(src, root)
    return repo
