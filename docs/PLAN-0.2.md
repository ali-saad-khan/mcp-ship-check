# mcp-ship-check 0.2: GitHub Action and PR comment

**Goal:** one line in a workflow makes every pull request to an MCP server repo show its ship-readiness report, and fail the check if it drops below a bar. Each repo that adopts it shows the tool's name. This is the biggest distribution lever on the plan (`channel repo docs/mcp-plan.md`).

## Design
- **Composite action** (`action.yml` at the repo root): sets up Python, installs `mcp-ship-check` (pinned to the version the action ships with), runs it, writes the report to the job summary, and on pull requests creates or updates ONE comment (found by a hidden marker) instead of adding a new one per push.
- **Inputs:** `path` (default `.`), `command` (optional: enables live checks), `min-score` (default 0), `strict` (fail on warnings), `comment` (default true), `version` (default the action's own).
- **Outputs:** `score`, `grade`, `failures`, `warnings`.
- **CLI addition:** `--min-score N` exits 1 when the score is below N (also useful outside the action).
- **Security:** static mode never runs repo code, so it is the default. `command` runs the server and therefore executes the repo's code: documented as "only on code you trust, never on pull requests from forks". The comment step needs only `pull-requests: write` and uses the workflow's own token; no secrets are read or printed.
- **Fork PRs:** their token is read-only, so commenting is skipped with a notice and the summary and the exit code still work.

## Tests
CLI `--min-score` unit tests; the action runs against this repo in CI (static, comment off on push); fixture repos for pass/fail exit paths; a shell-script test for the comment-marker logic with a fake `gh`.

## Ship
Release `v0.2.0`, PyPI 0.2.0, floating `v0` tag for the action, README section with the copy-paste workflow, case study update, then update the Glama build pin (build step pins the PyPI version).


