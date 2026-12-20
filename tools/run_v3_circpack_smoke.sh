#!/usr/bin/env bash
# [AI-DRAFT] R01 native CPU smoke with a fixed request budget.
# Usage: bash tools/run_v3_circpack_smoke.sh /abs/work /abs/private/key-file [IDEA_BUNDLE TARGET_RUBRICS]
set -euo pipefail
umask 077
if [ "$#" -ne 2 ] && [ "$#" -ne 4 ]; then echo "usage: $0 WORK KEY_FILE [IDEA_BUNDLE TARGET_RUBRICS]" >&2; exit 2; fi
work="$(realpath "$1")"
key="$(realpath "$2")"
scripts="$(cd "$(dirname "$0")" && pwd)"
[[ "$key" != "$work/"* ]] || { echo "Keep API key outside mounted work directory" >&2; exit 2; }
test -s "$key"
test "$(git -C "$work/upstream" rev-parse HEAD)" = b6a5bb2f4128e011c8b87faf2f4fc7520139a66f
test -z "$(git -C "$work/upstream" status --porcelain --untracked-files=no)"
test "$("$work/npm/node_modules/.bin/headless" --version)" = 0.7.0
test "$("$work/npm/node_modules/.bin/opencode" --version)" = 1.18.29
command -v bwrap >/dev/null
mkdir -p "$work/safe-home" "$work/runtime-logs" "$work/upstream/results"
max_requests=20; max_bytes=600000; max_output=32768; wall=420
if [ "$#" -eq 4 ]; then
  # Resume an already generated idea without paying to generate it again.
  input="$(mktemp -d "$work/continuation-input-XXXXXX")"
  destination="$(mktemp -d "$work/upstream/results/continuation-XXXXXX")"
  "$work/upstream/.venv/bin/python" - "$work/upstream" "$3" "$4" "$input" <<'PYTHON'
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from src.orchestrator.idea_bundle import normalize_idea_bundle, normalize_target_rubrics_payload
idea = normalize_idea_bundle(json.loads(Path(sys.argv[2]).read_text()), 1)
rubrics = normalize_target_rubrics_payload(json.loads(Path(sys.argv[3]).read_text()))
if rubrics != idea["target_rubrics"]:
    raise SystemExit("idea and rubric bundle mismatch")
out = Path(sys.argv[4])
(out / "idea_bundle.json").write_text(json.dumps(idea, indent=2))
(out / "target_rubrics.json").write_text(json.dumps(rubrics, indent=2))
PYTHON
  cp "$work/upstream/src/prompts/harness_edit.md" "$input/instruct.md"
  printf '\n# Smoke budget\nUse minimal tool calls. Read the starter source once, then clone and implement the candidate and memory entries. Keep the algorithm bounded to a few seconds of CPU time, with a valid fallback packing and no external dependencies beyond NumPy/SciPy. Do not execute tests. Finish immediately after writing the required artifacts.\n' >> "$input/instruct.md"
  max_requests=15; max_bytes=1800000; max_output=24576; wall=320
  command=(bash src/scripts/run.sh --agent opencode --agent-model deepseek/deepseek-flash
    --task-dir examples/circpack --results-dir "$destination" --seed-program examples/circpack/program_0
    --idea-file "$input/idea_bundle.json" --rubrics-file "$input/target_rubrics.json"
    --instruct "$input/instruct.md" --attempt-id r01-continuation --idea-dir-name r01-continuation
    --max-program-evals-per-attempt 1 --harness-evaluated-attempt
    --agent-timeout-seconds 210 --harness-evaluation-timeout-seconds 60)
  extra_mounts=(--ro-bind "$input" "$input")
else
  command=("$work/upstream/.venv/bin/agsci" run examples/circpack container.enabled=false
    execution.phases=investigation agent.name=opencode agent.model=deepseek/deepseek-flash
    investigation.execution.max_idea_cycles=1 investigation.execution.max_idea_generation_attempts=1
    investigation.execution.max_program_evals_per_attempt=1 investigation.execution.harness_evaluated_attempts=true
    investigation.execution.idea_timeout_seconds=160 investigation.execution.run_timeout_seconds=160
    investigation.execution.harness_evaluation_timeout_seconds=60 logging.format=json)
  extra_mounts=()
fi
ledger="$(mktemp "$(dirname "$work")/v3-usage-XXXXXX.jsonl")"
log="$(mktemp "$work/runtime-logs/live-XXXXXX.log")"
python3 "$scripts/v3_deepseek_relay.py" --key-file "$key" --ledger "$ledger" --port 8761 \
  --max-requests "$max_requests" --max-input-bytes "$max_bytes" --max-output-tokens "$max_output" >"$log.proxy" 2>&1 &
relay_pid=$!
trap 'kill "$relay_pid" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$relay_pid"
curl --noproxy '*' -fsS http://127.0.0.1:8761/v1/models >/dev/null

export PATH="$work/npm/node_modules/.bin:$work/upstream/.venv/bin:$PATH"
export HEADLESS_BIN="$work/npm/node_modules/.bin/headless"
# Dummy key only; real key is in the host relay outside the mounted directory.
export DEEPSEEK_API_KEY=local-relay
unset OPENAI_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY CODEX_API_KEY
export OPENCODE_CONFIG_CONTENT='{"$schema":"https://opencode.ai/config.json","provider":{"deepseek":{"npm":"@ai-sdk/openai-compatible","options":{"baseURL":"http://127.0.0.1:8761/v1","apiKey":"local-relay"},"models":{"deepseek-flash":{"name":"DeepSeek Flash","limit":{"context":131072,"output":2048}}}}},"model":"deepseek/deepseek-flash","permission":"allow","autoupdate":false}'
export NO_PROXY="127.0.0.1,localhost,${NO_PROXY:-}" no_proxy="127.0.0.1,localhost,${no_proxy:-}"
if [[ -n "${CODEX_PROXY_CERT:-}" ]]; then
  export NODE_EXTRA_CA_CERTS="$CODEX_PROXY_CERT" SSL_CERT_FILE="$CODEX_PROXY_CERT"
  export REQUESTS_CA_BUNDLE="$CODEX_PROXY_CERT" GIT_SSL_CAINFO="$CODEX_PROXY_CERT"
fi
export UV_NATIVE_TLS=true GIT_AUTHOR_NAME=R01 GIT_AUTHOR_EMAIL=r01@example.invalid
export GIT_COMMITTER_NAME=R01 GIT_COMMITTER_EMAIL=r01@example.invalid
export HOME="$work/safe-home" XDG_CACHE_HOME="$work/safe-home/.cache"
export XDG_CONFIG_HOME="$work/safe-home/.config" XDG_DATA_HOME="$work/safe-home/.local/share"
export UV_CACHE_DIR="$work/safe-home/uv-cache"

# Filesystem/PID isolation, shared network. No Docker, no separate final-evaluation phase.
# Work may be any mounted directory. bwrap makes parent directories for the bind.
printf 'run log: %s\nusage ledger: %s\n' "$log" "$ledger"
set +e
timeout "${wall}s" bwrap --die-with-parent --ro-bind /usr /usr --ro-bind /opt /opt --ro-bind /etc /etc \
  --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/sbin /sbin \
  --bind "$work" "$work" --ro-bind "$work/upstream" "$work/upstream" \
  --bind "$work/upstream/results" "$work/upstream/results" --ro-bind "$work/npm" "$work/npm" \
  "${extra_mounts[@]}" --tmpfs /tmp --unshare-pid --proc /proc --dev /dev --chdir "$work/upstream" -- \
  "${command[@]}" >"$log" 2>&1
rc=$?
set -e
printf 'pipeline exit: %s\n' "$rc"
exit "$rc"
