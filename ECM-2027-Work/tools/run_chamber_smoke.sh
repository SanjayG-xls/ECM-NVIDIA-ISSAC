#!/usr/bin/env bash
set -e -o pipefail
umask 077
cd "/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure"
source .venv/bin/activate
setup=/root/ecm2027-setup
export ROBOFINALS_EVAL_CPU_THREADS="${ROBOFINALS_EVAL_CPU_THREADS:-8}"
if [[ $# -eq 0 ]]; then
  set -- "--kit_args=--/renderer/multiGpu/enabled=false --/rtx/shaderDb/driverShaderCachePath=$setup/gui-driver-cache-yeuIUVom --/rtx-transient/psoDb/verboseShaderGroupCompilationStats=true --/rtx-transient/psoDb/serializeAllCompiles=true"
fi
run_dir=$(mktemp -d "$setup/chamber-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
printf '%s\n' "$run_dir"
cp "$setup/configs/chamber_server.json" "$run_dir/chamber_server.json"
git diff --binary HEAD > "$run_dir/source.patch"
{
  printf 'start_utc=%s\n' "$(date -u +%FT%TZ)"
  printf 'source_commit=%s\n' "$(git rev-parse HEAD)"
  printf 'isaac_lab_commit=%s\n' "$(git -C .deps/IsaacLab rev-parse HEAD)"
  printf 'isaac_sim_version=6.0.1.0\n'
  printf 'test=single_environment_official_example_policy_smoke\nbackup=local_only_authorized\ndisplay=:1\n'
  printf 'vulkan_manifest=/usr/share/vulkan/icd.d/nvidia_icd.json\n'
  printf 'evaluator_extra_args='
  printf '%q ' "$@"
  printf '\n'
  printf 'evaluator_cpu_threads=%s\n' "${ROBOFINALS_EVAL_CPU_THREADS:-1}"
  sha256sum "$run_dir/chamber_server.json" "$run_dir/source.patch" examples/policy_docker/example_policy.py
} > "$run_dir/manifest.txt"
setsid env DISPLAY=:1 XDG_RUNTIME_DIR=/run/user/0 OMNI_KIT_ALLOW_ROOT=1 PYTHONUNBUFFERED=1 \
  VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json \
  ./scripts/run_eval_env.sh --viz kit --eval_env_config "$run_dir/chamber_server.json" \
  --ipc_host 127.0.0.1 --ipc_port 50000 --eval_record_dir "$run_dir/episodes" \
  --eval_metrics_path "$run_dir/metrics.json" "$@" > "$run_dir/server.log" 2>&1 &
server_pid=$!
cleanup() {
  status=$?
  trap - EXIT
  if kill -0 "$server_pid" 2>/dev/null; then
    kill -TERM -- "-$server_pid" 2>/dev/null || true
    for _ in {1..20}; do
      kill -0 "$server_pid" 2>/dev/null || break
      sleep 1
    done
    if kill -0 "$server_pid" 2>/dev/null; then
      kill -KILL -- "-$server_pid" 2>/dev/null || true
    fi
  fi
  wait "$server_pid" 2>/dev/null || true
  kit_log=$(sed -n '/Logging to file: /{s/^.*Logging to file: //p;q;}' "$run_dir/server.log")
  if [[ -f "$kit_log" ]]; then cp "$kit_log" "$run_dir/kit.log"; fi
  {
    printf 'end_utc=%s\n' "$(date -u +%FT%TZ)"
    printf 'smoke_exit_code=%s\n' "$status"
  } >> "$run_dir/manifest.txt"
  (cd "$run_dir" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 -r sha256sum > SHA256SUMS && sha256sum -c SHA256SUMS)
  exit "$status"
}
trap cleanup EXIT
ECM_RUN_DIR="$run_dir" ECM_SERVER_PID="$server_pid" PYTHONPATH="$PWD" PYTHONUNBUFFERED=1 timeout -k 10 390 \
  python "$setup/tools/check_chamber_live.py" 2>&1 | tee "$run_dir/client.log"
if [[ -n "${ECM_SMOKE_VIEW_SECONDS:-}" ]]; then
  printf 'Keeping the Chamber Service window open for %s seconds.\n' "$ECM_SMOKE_VIEW_SECONDS"
  sleep "$ECM_SMOKE_VIEW_SECONDS"
fi
