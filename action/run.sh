#!/usr/bin/env bash
# Runs mcp-ship-check, writes the report to the job summary and sets the step outputs.
# Inputs arrive as environment variables so nothing from the workflow is ever interpolated into shell code.
set -uo pipefail
dir="${REPORT_DIR:-${RUNNER_TEMP:-/tmp}/mcp-ship-check}"
args=("${INPUT_PATH:-.}" --write "$dir")
[ -n "${INPUT_COMMAND:-}" ] && args+=(--command "$INPUT_COMMAND")
[ "${INPUT_STRICT:-false}" = "true" ] && args+=(--strict)
[ -n "${INPUT_MIN_SCORE:-}" ] && [ "${INPUT_MIN_SCORE}" != "0" ] && args+=(--min-score "$INPUT_MIN_SCORE")
mcp-ship-check "${args[@]}"
code=$?
if [ -f "$dir/report.json" ]; then
  score=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["score"])' "$dir/report.json")
  grade=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["grade"])' "$dir/report.json")
  fails=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["counts"]["fail"])' "$dir/report.json")
  warns=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))["counts"]["warn"])' "$dir/report.json")
  [ -n "${GITHUB_STEP_SUMMARY:-}" ] && cat "$dir/report.md" >> "$GITHUB_STEP_SUMMARY"
else
  score=0; grade=D; fails=0; warns=0
fi
if [ -n "${GITHUB_OUTPUT:-}" ]; then
  { echo "score=$score"; echo "grade=$grade"; echo "failures=$fails"; echo "warnings=$warns"; echo "exit_code=$code"; } >> "$GITHUB_OUTPUT"
fi
exit 0
