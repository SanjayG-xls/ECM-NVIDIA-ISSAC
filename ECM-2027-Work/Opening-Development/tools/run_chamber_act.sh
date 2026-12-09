#!/usr/bin/env bash
set -euo pipefail
umask 077

setup=/root/ecm2027-setup
project="/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure"
checkpoint="${ECM_ACT_CHECKPOINT:-$setup/4}"
port=51007
if ss -H -ltn "( sport = :$port )" | grep -q .; then
  printf 'ACT test port %s is already in use.\n' "$port" >&2
  exit 1
fi
cd "$project"
source .venv/bin/activate
run=$(mktemp -d "$setup/chamber-act-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
printf 'ACT run directory: %s\n' "$run"
cp "${ECM_ACT_EVAL_CONFIG:-$setup/configs/chamber_server.json}" "$run/chamber_server.json"
cp "$setup/official-assets/source-manifest.json" "$run/asset-provenance.json"
if [[ -f "$setup/official-assets/additional-act-checkpoints.json" ]]; then
  cp "$setup/official-assets/additional-act-checkpoints.json" "$run/additional-checkpoint-provenance.json"
fi
cp examples/policy_docker/act_policy.py "$run/act_policy.py"
git diff --binary HEAD > "$run/source.patch"
{
  printf 'start_utc=%s\nsource_commit=%s\n' "$(date -u +%FT%TZ)" "$(git rev-parse HEAD)"
  printf 'test=closed_loop_ecm_act\nbackup=local_only_authorized\n'
  printf 'checkpoint=%s\n' "$(realpath "$checkpoint")"
  printf 'policy_args='; printf '%q ' "$@"; printf '\n'
  sha256sum "$checkpoint/model.safetensors" "$run/chamber_server.json" "$run/act_policy.py"
} > "$run/manifest.txt"

kit_args="--no-window --/renderer/multiGpu/enabled=false"
kit_args+=" --/rtx/shaderDb/driverShaderCachePath=$setup/gui-driver-cache-yeuIUVom"
kit_args+=" --/rtx-transient/psoDb/verboseShaderGroupCompilationStats=true"
kit_args+=" --/rtx-transient/psoDb/serializeAllCompiles=true"
setsid env DISPLAY=:1 XDG_RUNTIME_DIR=/run/user/0 OMNI_KIT_ALLOW_ROOT=1 PYTHONUNBUFFERED=1 \
  ROBOFINALS_EVAL_CPU_THREADS=8 VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json \
  ./scripts/run_eval_env.sh --viz none --experience isaaclab.python.headless.rendering.kit \
  --eval_env_config "$run/chamber_server.json" --ipc_host 127.0.0.1 --ipc_port "$port" \
  --eval_record_dir "$run/episodes" --eval_metrics_path "$run/metrics.json" \
  "--kit_args=$kit_args" > "$run/server.log" 2>&1 &
server_pid=$!

finish() {
  status=$?
  trap - EXIT
  if kill -0 "$server_pid" 2>/dev/null; then
    kill -TERM -- "-$server_pid" 2>/dev/null || true
    for _ in {1..22}; do
      kill -0 "$server_pid" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$server_pid" 2>/dev/null; then
      kill -KILL -- "-$server_pid" 2>/dev/null || true
    fi
  fi
  wait "$server_pid" 2>/dev/null || true
  printf 'end_utc=%s\nclient_exit_code=%s\n' "$(date -u +%FT%TZ)" "$status" >> "$run/manifest.txt"
  (cd "$run" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 -r sha256sum > SHA256SUMS)
  if [[ -f "$run/metrics.json" ]]; then
    python - "$run/metrics.json" <<'PY'
import json
from pathlib import Path
import sys

path = Path(sys.argv[1])
result = json.loads(path.read_text())["chamber_process"]
print(f"Open chamber: {result['stage_scores']['1. Lift off chamber top']}/2")
print(f"Process score: {result['process_score']}/{result['max_score']}")
print(f"Score report: {path}")
PY
  fi
  exit "$status"
}
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

ECM27_EVAL_ENDPOINT="127.0.0.1:$port" HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1 timeout -k 15 480 \
  "$setup/act-venv/bin/python" -m examples.policy_docker.act_policy --checkpoint "$checkpoint" "$@" \
  2>&1 | tee "$run/client.log"
