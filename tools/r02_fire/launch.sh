#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$(pwd)"; work="$root/fire-work"; v3="$root/v3-work"; arm="$1"
port=8763; [ "$arm" = v3 ] && port=8764
log="$work/log/$arm"; mkdir -p "$log"
python3 "$(dirname "${BASH_SOURCE[0]}")/bounded_relay.py" --key-file "${R02_KEY_FILE:?set absolute private key path}" --ledger "$log/usage.jsonl" --port "$port" --max-requests 30 --max-input-bytes 4000000 --max-output-tokens 48000 >"$log/relay.log" 2>&1 &
pid=$!; trap 'kill "$pid" 2>/dev/null || true' EXIT
sleep 1
export PATH="$v3/npm/node_modules/.bin:$v3/upstream/.venv/bin:$PATH"
export HEADLESS_BIN="$v3/npm/node_modules/.bin/headless"
export DEEPSEEK_API_KEY=local-relay
unset OPENAI_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY CODEX_API_KEY || true
export OPENCODE_CONFIG_CONTENT="{\"\$schema\":\"https://opencode.ai/config.json\",\"provider\":{\"deepseek\":{\"npm\":\"@ai-sdk/openai-compatible\",\"options\":{\"baseURL\":\"http://127.0.0.1:$port/v1\",\"apiKey\":\"local-relay\"},\"models\":{\"deepseek-flash\":{\"name\":\"DeepSeek Flash\",\"limit\":{\"context\":131072,\"output\":2048}}}}},\"model\":\"deepseek/deepseek-flash\",\"permission\":\"allow\",\"autoupdate\":false}"
export NO_PROXY="127.0.0.1,localhost,${NO_PROXY:-}" no_proxy="127.0.0.1,localhost,${no_proxy:-}"
export NODE_EXTRA_CA_CERTS="$CODEX_PROXY_CERT" SSL_CERT_FILE="$CODEX_PROXY_CERT" REQUESTS_CA_BUNDLE="$CODEX_PROXY_CERT" GIT_SSL_CAINFO="$CODEX_PROXY_CERT" UV_NATIVE_TLS=true
export HOME="$work/$arm-home" XDG_CACHE_HOME="$work/$arm-home/.cache" XDG_CONFIG_HOME="$work/$arm-home/.config" XDG_DATA_HOME="$work/$arm-home/.local/share" UV_CACHE_DIR="$work/$arm-home/uv-cache"
export GIT_AUTHOR_NAME=R02 GIT_COMMITTER_NAME=R02 GIT_AUTHOR_EMAIL=r02@example.invalid GIT_COMMITTER_EMAIL=r02@example.invalid
base=(bwrap --die-with-parent --ro-bind /usr /usr --ro-bind /opt /opt --ro-bind /etc /etc --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/sbin /sbin --bind "$HOME" "$HOME" --ro-bind "$v3/npm" "$v3/npm" --ro-bind "$v3/upstream" "$v3/upstream" --tmpfs /tmp --unshare-pid --proc /proc --dev /dev)
if [ "$arm" = native ]; then
  cmd=("${base[@]}" --bind "$work/native" "$work/native" --chdir "$work/native" -- headless opencode --model deepseek/deepseek-flash --prompt-file "$work/native/prompt.md" --work-dir "$work/native" --allow yolo --json --timeout 280)
else
  cmd=("${base[@]}" --ro-bind "$work/task" "$work/task" --bind "$v3/upstream/results" "$v3/upstream/results" --chdir "$v3/upstream" -- "$v3/upstream/.venv/bin/agsci" run "$work/task" container.enabled=false execution.phases=investigation agent.name=opencode agent.model=deepseek/deepseek-flash investigation.execution.max_idea_cycles=1 investigation.execution.max_idea_generation_attempts=1 investigation.execution.max_program_evals_per_attempt=1 investigation.execution.harness_evaluated_attempts=true investigation.execution.idea_timeout_seconds=230 investigation.execution.run_timeout_seconds=230 investigation.execution.harness_evaluation_timeout_seconds=60 logging.format=json versioning.enabled=false)
fi
date +%s >"$log/start"
set +e
timeout 420s "${cmd[@]}" >"$log/trace.log" 2>&1
rc=$?
set -e
date +%s >"$log/end"
echo "$rc" >"$log/exit"
exit "$rc"
