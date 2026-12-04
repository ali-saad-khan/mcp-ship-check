---
name: mcp-ship-check
description: Check that an MCP server repo is ready to ship and fix what is missing, then publish it to directories. Runs the mcp-ship-check CLI (annotation hints, tests per tool, README, packaging, secrets, live stdio handshake, Glama build spec), applies the fixes, and walks through PyPI, git tag, Glama claim and release, awesome-mcp-servers and other listings. Use for "is my MCP server ready to publish", "ship my MCP server", "Glama build fails", "add tool annotations", "MCP quality score", "submit to MCP directories".
---

# mcp-ship-check

Ship an MCP server the way registries and scanners expect. Static checks never run the repo's code; **live checks execute the server command, so only run them on code you trust.**

## 0. Install
```bash
pip install "mcp-ship-check[mcp]"      # CLI + optional MCP server (mcp-ship-check-mcp)
```

## 1. Check
```bash
mcp-ship-check .                       # static: safe, reads files only
mcp-ship-check . --live                # + start the repo's console script over stdio and inspect the real tools
mcp-ship-check . --command "my-server" # same, explicit command
mcp-ship-check . --markdown            # paste into a PR; --json for CI; --strict fails on warnings too
```
Read the FAIL lines first (they exit 1), then WARN, then INFO. Each carries a `fix:`.

## 2. Fix, in this order
1. **Secrets** (`sec.secrets`, `sec.env_tracked`): rotate first, then remove from the repo and history.
2. **Annotations**: every tool needs all four hints as explicit booleans: `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`. Rule of thumb: pure readers `read_only=True, destructive=False, idempotent=True`; tools that write or overwrite files `read_only=False, destructive=True`; anything calling the network `open_world=True`; anything that runs code the caller supplies is destructive and not idempotent.
3. **Tests**: one test per tool name at minimum (scanners count this), plus a test that starts the server.
4. **README**: install line, an `mcpServers` config snippet, one line per tool.
5. **Parameter descriptions**: `Annotated[str, Field(description="...")]`. Do not put `from __future__ import annotations` in the module that defines tools if you alias types locally; pydantic cannot resolve them.
6. **stdout**: never `print()` in a stdio server; log to stderr.
7. **Packaging**: console script, `if __name__ == "__main__": main()`, project URLs, classifiers, a git tag and GitHub release for the version.

Re-run until no FAIL remains. Aim for grade A.

## 3. Publish
Follow `references/directories.md` (order matters: PyPI, tag and release, Glama, then lists that require Glama). Ask the owner before any public step: PyPI upload, GitHub release, directory submissions, PRs and posts are all outward actions.

## 4. Glama build (the traps)
`mcp-ship-check` prints a recommended spec (`glama.spec`). The default `uv sync` build usually fails because the `mcp` extra is not installed and the console script is not on PATH. Use build steps that install the published package into `/usr/local/bin/python` and a command `mcp-proxy -- python -m <module>`. Add `apt-get` steps first if the server needs ffmpeg, fonts or other system tools. Run **Build**, read the test page if it fails (reload it; it does not live-update), then **Build & Release**. The form resets on reload until a build has saved it.
