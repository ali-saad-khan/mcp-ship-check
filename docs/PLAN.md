# mcp-ship-check: plan

**Goal:** one command tells an MCP server author whether the repo is ready to ship, and exactly what to fix. Free MIT release first; pricing only on demand (see the channel repo's `docs/tools-roadmap.md`).

**Why it is needed:** the open gap in MCP is quality, not categories. Shipping versereel took a day of avoidable traps: missing annotation hints, a Glama default build that cannot start the server, no release, no test per tool. This tool automates that checklist.

**What it is:** a dependency-free Python CLI (`mcp-ship-check`), an MCP server wrapping it (`mcp-ship-check-mcp`, annotated and self-checked), and a Claude skill that walks through fixing and shipping.

## Checks
- **Repo:** LICENSE, README with install and each tool named, CI, tests, tests that name every tool, secrets scan, tracked `.env`, git tag for the version.
- **Python packaging:** pyproject metadata, entry point, `mcp` dependency (warn if only an optional extra: Glama's default `uv sync` will not install it), `__main__` guard so `python -m pkg.module` starts the server.
- **Tools (static, AST):** `@x.tool(...)` found, all four annotation hints explicit.
- **Live (opt-in, runs the server command):** stdio handshake, time to ready, clean stdout, tool descriptions, all four hints, parameter descriptions, snake_case names.
- **Glama:** recommended build spec printed for the Admin form.
- Score 0-100 and grade; exit code 1 on any FAIL (`--strict`: also on WARN); text, JSON or Markdown output.

## Phases (one at a time, each shippable)
1. **Core:** repo and packaging checks, static tool scan, report, CLI, tests. 
2. **Live:** stdlib JSON-RPC stdio client, live checks, fake-server tests.
3. **MCP server + skill:** `check_repo` (read-only), `check_live` (runs a command, flagged as such), `list_checks`; SKILL.md and directory reference.
4. **Ship:** GitHub repo, CI green, dogfood (run it on versereel and itself), PyPI, Glama claim and release, M8ven badge.
5. **Advertise:** README with real output, portfolio case study, LinkedIn post draft, directory submissions (mcpservers.org, awesome-mcp-servers PR), Show HN draft. Posts and PRs only after the owner's go.

## Safety
Static mode never executes repo code. Live mode starts the given command: only use it on code you trust, ideally in a container.

## Pricing ideas (later, on demand)
Hosted GitHub App or Action that comments the report on PRs; Pro rules (supply-chain, schema quality); consulting. Core stays free.
