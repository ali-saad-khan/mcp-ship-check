#!/usr/bin/env bash
# Creates or updates ONE pull-request comment (found by a hidden marker). Needs `pull-requests: write`.
set -uo pipefail
marker='<!-- mcp-ship-check -->'
dir="${REPORT_DIR:-${RUNNER_TEMP:-/tmp}/mcp-ship-check}"
event="${GITHUB_EVENT_PATH:?no event payload}"
[ -f "$dir/report.md" ] || { echo "no report to comment"; exit 0; }
if [ "$(jq -r '.pull_request.head.repo.fork // false' "$event")" = "true" ]; then
  echo "::notice::Pull request is from a fork, so the token is read-only: skipping the comment (the job summary and exit code still work)."
  exit 0
fi
pr=$(jq -r '.pull_request.number' "$event")
body="$marker"$'\n'"$(cat "$dir/report.md")"
existing=$(gh api "repos/${GITHUB_REPOSITORY}/issues/${pr}/comments" --paginate --jq ".[] | select(.body | startswith(\"${marker}\")) | .id" | head -1)
if [ -n "$existing" ]; then
  gh api -X PATCH "repos/${GITHUB_REPOSITORY}/issues/comments/${existing}" -f body="$body" >/dev/null && echo "updated comment $existing"
else
  gh api -X POST "repos/${GITHUB_REPOSITORY}/issues/${pr}/comments" -f body="$body" >/dev/null && echo "created comment"
fi
exit 0
