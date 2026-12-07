# mcp-ship-check

**Pre-flight checker for MCP servers.** One command tells you whether your repo is ready to publish and exactly what to fix: tool annotations, tests per tool, README, packaging, committed secrets, a live stdio handshake against the real server, and the Glama build spec that actually works.

Most MCP servers listed in directories are abandoned or break on first run. This is the checklist that avoids that, as a CLI, an MCP server and a Claude Code skill. No dependencies for the CLI.

[![mcp-ship-check MCP server](https://glama.ai/mcp/servers/ali-saad-khan/mcp-ship-check/badges/score.svg)](https://glama.ai/mcp/servers/ali-saad-khan/mcp-ship-check)

<p align="center"><img src="https://raw.githubusercontent.com/ali-saad-khan/mcp-ship-check/main/docs/demo.gif" alt="mcp-ship-check finding three issues in versereel, then passing after the fix" width="720"></p>

Real run on [versereel](https://github.com/ali-saad-khan/versereel): the checker found missing project URLs, classifiers and parameter descriptions; after the fix (v0.1.3) it goes from 95 to 98.

```console
$ pip install mcp-ship-check
$ mcp-ship-check path/to/your-server --live

PASS  LICENSE file present
PASS  tools discovered statically
      5 tools: check_environment, fetch_poem, make_music_bed, plan_poem, render_poem
PASS  every tool is named in a test
WARN  mcp dependency declared where default installs get it
      mcp is only in the optional extra [mcp]
      fix: A plain `uv sync` or `pip install .` will not install it and the server will not start. ...
PASS  stdio initialize and tools/list succeed
      ready in 1.2s; versereel 2.x; 5 tools
PASS  all four annotation hints on every tool (live)
WARN  every parameter is described
      17/17 parameters have no description, e.g. plan_poem.title, plan_poem.stanzas, ...
INFO  recommended Glama build spec
      Build steps: ["uv pip install --python /usr/local/bin/python --break-system-packages 'versereel[mcp]==0.1.2'", ...]
      CMD arguments: ['mcp-proxy', '--', 'python', '-m', 'versereel.mcp_server']

score 95/100 (grade A)  18 pass, 3 warn, 0 fail
```

## What it checks

| Area | Checks |
|---|---|
| Repo | LICENSE, README (install + client config + every tool named), CI runs tests, tests exist and name every tool, git tag for the version |
| Packaging | pyproject metadata, console-script entry point, `python -m` start-up guard, `mcp` dependency reachable by a default install |
| Tools (static, AST) | `@x.tool(...)` found; all four annotation hints (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) explicit; TypeScript `server.tool(...)` names found |
| Security | known key patterns (placeholders ignored), tracked `.env`/keys, `eval`/`exec`/`shell=True` to review |
| Live (opt-in) | stdio `initialize` + `tools/list` within 10 s, clean stdout (no stray `print`), real tool descriptions, all four hints, parameter descriptions, snake_case names |
| Glama | prints the build steps and command to paste into Glama's Admin > Dockerfile |

Score is 0-100 with grade A-D. Exit code is 1 on any FAIL (`--strict`: warnings too), so it works in CI.

```bash
mcp-ship-check .                        # static: reads files, never runs your code
mcp-ship-check . --live                 # also starts the repo's console script and inspects the real tools
mcp-ship-check . --command "my-server"  # explicit launch command
mcp-ship-check . --markdown             # paste into a PR;  --json for CI;  --list-checks
```

### In CI
```yaml
- run: pip install mcp-ship-check
- run: mcp-ship-check . --command my-server --strict
```

## GitHub Action: a report on every pull request
```yaml
name: mcp-ship-check
on: [pull_request]
permissions:
  contents: read
  pull-requests: write      # only needed for the comment
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: ali-saad-khan/mcp-ship-check@v0.2.0
        with:
          min-score: 90      # fail the check below this score (default 0 = only FAIL results fail)
```
It posts **one** comment and updates it on every push, writes the report to the job summary, and exposes `score`, `grade`, `failures` and `warnings` as outputs. Inputs: `path`, `command` (enables live checks), `min-score`, `strict`, `comment`, `version`, `python-version`.

**Security.** The default is static mode, which never runs your code. Setting `command` starts your server and so **executes the repository's code**: only use it on code you trust, and not for pull requests from forks. For fork pull requests the token is read-only, so the comment is skipped (with a notice) while the summary and the pass/fail result still work. Action inputs reach the scripts as environment variables and are never interpolated into shell code; a test enforces that.

## Safety
Static mode only reads files. **`--live` / `--command` start the server process**, so only use them on code you trust (ideally inside a container). The MCP server wrapper keeps these apart: `check_repo` is read-only; `check_live` is annotated as destructive because it runs a command.

## As an MCP server
```bash
pip install "mcp-ship-check[mcp]"
```
```json
{ "mcpServers": { "mcp-ship-check": { "command": "mcp-ship-check-mcp" } } }
```
Tools: `check_repo` (static, read-only), `check_live` (runs the server command), `list_checks`.

## As a Claude Code skill
Copy `skill/mcp-ship-check/` to `~/.claude/skills/mcp-ship-check/`. It runs the checker, applies fixes in the right order, and walks through PyPI, release, Glama and directory listings (`references/directories.md`).

## Why these checks
Case study: [saadconsulting.tech/projects/mcp-ship-check-mcp-server](https://saadconsulting.tech/projects/mcp-ship-check-mcp-server).

They come from shipping [versereel](https://github.com/ali-saad-khan/versereel): missing annotation hints, a Glama default build that could not start the server (extra not installed, entry point not on PATH), no release, and no test per tool each cost time. The checker dogfoods itself: CI runs it against its own MCP server.

## Limits
Static tool discovery understands Python `@x.tool(...)` decorators and simple TypeScript `server.tool("name", ...)` calls; tools registered another way are only seen in live mode. The Glama spec assumes a package published on PyPI. Checks are heuristics, not a security audit.

## Develop
```bash
git clone https://github.com/ali-saad-khan/mcp-ship-check && cd mcp-ship-check
uv venv && uv pip install -e ".[dev,mcp]" && pytest
```

## Author
Built by Saad Ali Khan, a full stack and AI engineer. Portfolio: [saadconsulting.tech](https://saadconsulting.tech). Available for freelance work on AI tooling, MCP servers and automation.

## Licence
MIT
