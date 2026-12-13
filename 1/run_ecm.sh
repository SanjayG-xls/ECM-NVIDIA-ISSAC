#!/usr/bin/env bash
set -euo pipefail
umask 077
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project="$repo/ECM Setup Procedure"
work="$(realpath -m "${ECM_WORK_DIR:-$repo/.ecm-local}")"
sim_python="${ECM_SIM_PYTHON:-$project/.venv/bin/python}"
act_python="${ECM_ACT_PYTHON:-$work/act-venv/bin/python}"
mode="${1:-}"
case "$mode" in
  replay|smoke|act|bimanual|vision|gui) shift ;;
  *) printf 'Usage: %s {replay|smoke|act|bimanual|vision|gui} [policy or GUI options]\n' "$0" >&2; exit 2 ;;
esac
extract=0
pack=0
full_service=0
park_lid=0
if [[ "$mode" == vision ]]; then
  for arg in "$@"; do
    if [[ "$arg" == --extract ]]; then extract=1; fi
    if [[ "$arg" == --full-service ]]; then full_service=1; fi
    if [[ "$arg" == --pack ]]; then pack=1; fi
    if [[ "$arg" == --park-lid ]]; then park_lid=1; fi
  done
fi
if [[ ! -x "$sim_python" ]]; then printf 'Install the simulator with 1/setup.sh first.\n' >&2; exit 2; fi
if [[ "${ECM_VISIBLE:-0}" == 1 && -z "${DISPLAY:-}" ]]; then
  printf 'Visible mode requires an active desktop DISPLAY.\n' >&2
  exit 2
fi
if [[ -z "${DISPLAY:-}" ]]; then
  if [[ "$mode" == gui ]]; then printf 'Open an X11 desktop or VNC session first.\n' >&2; exit 2; fi
  exec xvfb-run -a -s '-screen 0 1280x720x24' "$0" "$mode" "$@"
fi
if [[ "$mode" != gui ]] && command -v xdpyinfo >/dev/null && ! xdpyinfo >/dev/null 2>&1; then
  exec env -u DISPLAY "$0" "$mode" "$@"
fi
mkdir -p "$work/runs"
if [[ -z "${XDG_RUNTIME_DIR:-}" || ! -d "$XDG_RUNTIME_DIR" ]]; then
  export XDG_RUNTIME_DIR="$work/xdg-runtime"
  install -d -m 700 "$XDG_RUNTIME_DIR"
fi
if [[ $EUID -eq 0 ]]; then export OMNI_KIT_ALLOW_ROOT=1; fi
if [[ -z "${VK_ICD_FILENAMES:-}" && -z "${VK_DRIVER_FILES:-}" && -r /usr/share/vulkan/icd.d/nvidia_icd.json ]]; then
  export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
fi
export PYTHON_BIN="$sim_python" PYTHONUNBUFFERED=1
export PATH="$(dirname "$sim_python"):$PATH"
export ROBOFINALS_EVAL_CPU_THREADS="${ROBOFINALS_EVAL_CPU_THREADS:-8}"
cd "$project"
if [[ "$mode" == gui ]]; then
  exec ./scripts/run_teleop.sh --task_config=galbot_keyboard.local --enable_cameras "$@"
fi
layout="$project/robofinals/data/assets/Scene/scene04_1.usd"
run="$(mktemp -d "$work/runs/$mode-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")"
cache="${ECM_SHADER_CACHE:-$work/shader-cache}"
mkdir -p "$cache"
kit_args="--/renderer/multiGpu/enabled=false --/app/asyncRendering=false --/app/asyncRenderingLowLatency=false --/omni/replicator/asyncRendering=false --/exts/isaacsim.core.throttling/enable_async=false"
sim_display_args=(--headless --viz none --experience isaaclab.python.headless.rendering.kit)
if [[ "${ECM_VISIBLE:-0}" == 1 ]]; then
  sim_display_args=(--viz kit)
else
  kit_args="--no-window $kit_args"
fi
if [[ "${ECM_SERIALIZE_SHADER_COMPILES:-1}" == 1 ]]; then
  kit_args+=" --/rtx-transient/psoDb/serializeAllCompiles=true"
fi
kit_args+=" --/rtx/shaderDb/driverShaderCachePath=\"$cache\""
printf 'Run directory: %s\n' "$run"
printf 'start_utc=%s\nsource_commit=%s\nmode=%s\n' "$(date -u +%FT%TZ)" "$(git rev-parse HEAD 2>/dev/null || echo local-integration)" "$mode" > "$run/manifest.txt"
if [[ "$mode" == replay ]]; then
  cp "${ECM_REPLAY_SOURCE:-$work/demo/open_chamber.hdf5}" "$run/open_chamber.hdf5"
  if ! timeout -k 15 420 ./scripts/run_replay_eval.sh "$run/open_chamber.hdf5" action \
      --enable_cameras --width 640 --height 480 --layout "$layout" "--kit_args=$kit_args" "$@" > "$run/replay.log" 2>&1; then
    tail -30 "$run/replay.log" >&2
    exit 1
  fi
  "$sim_python" - "$run" <<'PYREPLAY'
import json
from pathlib import Path
import sys

run = Path(sys.argv[1])
stage = "1. Lift off chamber top"
process = json.loads((run / "metrics.json").read_text())["chamber_process"]
score = process["stage_scores"][stage]
video = run / "isaac_replay_action_action.mp4"
print(f"Chamber opening replay: {score}/2. Video: {video}")
if score != 2 or not video.is_file() or video.stat().st_size < 1024:
    sys.exit("Replay did not reproduce the two-point result and its recording.")
PYREPLAY
  exit
fi
seed="${ECM_SEED:-1}"
printf 'seed=%s\n' "$seed" >> "$run/manifest.txt"
if [[ "$mode" == vision ]]; then
  policy_source="${ECM_VISION_POLICY_DIR:-examples/policy_docker}"
  cp "$policy_source"/{chamber_open_bimanual.py,galbot_kinematics.json} "$run/"
  printf 'policy_args=' >> "$run/manifest.txt"
  printf ' %q' "$@" >> "$run/manifest.txt"
  printf '\n' >> "$run/manifest.txt"
fi
record_exit() {
  local result=$1
  printf 'end_utc=%s\nexit_code=%s\n' "$(date -u +%FT%TZ)" "$result" >> "$run/manifest.txt"
  if [[ "$extract" == 1 ]]; then
    "$sim_python" "$repo/1/archive_extraction_runs.py" "$work"
  fi
}
if [[ "$extract" == 1 ]]; then
  trap 'record_exit "$?"' EXIT
fi
"$sim_python" - "$layout" "$seed" "$run/chamber.json" <<'PYCFG'
import json
from pathlib import Path
import sys

layout, seed, output = sys.argv[1:]
config = dict(task="ChamberServiceTask", robot="Galbot-Mobile", layout=layout, scene_backend="local",
              task_backend="local", device="cpu", num_envs=1, seed=int(seed), physics_backend="physx",
              enable_full_local_scene=True, replay_cfgs={"add_camera_to_observation": True})
Path(output).write_text(json.dumps(config, indent=2) + "\n")
PYCFG
port="${ECM_PORT:-51007}"
if [[ "$mode" == smoke ]]; then port=50000; fi
if ss -H -ltn "( sport = :$port )" | grep -q .; then printf 'Port %s is already in use.\n' "$port" >&2; exit 1; fi
ECM_LOCAL_LID_TRACE="${ECM_LOCAL_LID_TRACE:-$park_lid}" \
setsid ./scripts/run_eval_env.sh "${sim_display_args[@]}" \
  --eval_env_config "$run/chamber.json" --ipc_host 127.0.0.1 --ipc_port "$port" \
  --eval_record_dir "$run/episodes" --eval_metrics_path "$run/metrics.json" "--kit_args=$kit_args" > "$run/server.log" 2>&1 &
server_pid=$!
finish() {
  status=$?
  trap - EXIT
  if [[ "${ECM_VISIBLE:-0}" == 1 ]]; then
    printf 'Policy ended with exit code %s. Keeping Isaac Sim open for inspection. Close its window to finish.\n' "$status"
    while kill -0 "$server_pid" 2>/dev/null; do
      sleep 1
    done
  fi
  kill -TERM -- "-$server_pid" 2>/dev/null || true
  for _ in {1..22}; do
    kill -0 "$server_pid" 2>/dev/null || break
    sleep 1
  done
  kill -KILL -- "-$server_pid" 2>/dev/null || true
  wait "$server_pid" 2>/dev/null || true
  if [[ "$status" != 0 ]]; then tail -25 "$run/server.log" >&2; fi
  if [[ -f "$run/metrics.json" ]]; then
    "$sim_python" - "$run/metrics.json" "$extract" "$pack" "$full_service" <<'PYSCORE' || status=1
import json
import sys

process = json.load(open(sys.argv[1]))["chamber_process"]
scores = process["stage_scores"]
if sys.argv[4] == "1" and sum(scores.values()) != 13:
    sys.exit(f"Full service incomplete: {sum(scores.values())}/13 points")
opening = scores["1. Lift off chamber top"]
extraction = scores["2. Extract large part"]
packing = scores["3. Pack part into box"]
print(f"Opening: {opening}/2. Extraction: {extraction}/1. Packing: {packing}/1. Metrics: {sys.argv[1]}")
if sys.argv[3] == "1" and (opening, extraction, packing) != (2, 1, 1):
    sys.exit("The policy did not earn all opening, extraction, and packing points.")
if sys.argv[2] == "1" and (opening, extraction) != (2, 1):
    sys.exit("The policy did not earn both opening points and the extraction point.")
PYSCORE
  elif [[ "$mode" == vision && "$status" == 0 ]]; then
    printf 'The evaluator did not write metrics. See %s/server.log.\n' "$run" >&2
    status=1
  fi
  record_exit "$status" || status=1
  exit "$status"
}
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
if [[ "$mode" == smoke ]]; then
  ECM_RUN_DIR="$run" ECM_SERVER_PID="$server_pid" PYTHONPATH="$repo:$project" \
    timeout -k 10 390 "$sim_python" "$repo/1/check_chamber_live.py" | tee "$run/client.log"
elif [[ "$mode" == vision ]]; then
  "$sim_python" - "$port" "$server_pid" "${ECM_STARTUP_TIMEOUT:-180}" <<'PYREADY'
import os
import socket
import sys
import time
port, pid, budget = map(int, sys.argv[1:])
deadline = time.monotonic() + budget
while time.monotonic() < deadline:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        sys.exit("Isaac evaluator exited during startup. Inspect server.log")
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            break
    except OSError:
        time.sleep(1)
else:
    sys.exit(f"Isaac evaluator startup timed out after {budget}s. Inspect server.log")
PYREADY
  ECM_RUN_DIR="$run" ECM27_EVAL_ENDPOINT="127.0.0.1:$port" PYTHONPATH="$repo:$project" \
    timeout -k 15 "${ECM_POLICY_TIMEOUT:-480}" "$sim_python" "$run/chamber_open_bimanual.py" \
    --max-steps 1800 "$@" 2>&1 | tee "$run/client.log"
else
  checkpoint="${ECM_ACT_CHECKPOINT:-$work/models/checkpoint-40000/pretrained_model}"
  if [[ ! -x "$act_python" || ! -f "$checkpoint/model.safetensors" ]]; then
    printf 'Install ACT and fetch the requested checkpoint with 1/setup.sh or 1/fetch_assets.py.\n' >&2
    exit 2
  fi
  opts=()
  if [[ "$mode" == bimanual ]]; then opts+=(--bimanual-lid --bimanual-visual-align); fi
  ECM27_EVAL_ENDPOINT="127.0.0.1:$port" HF_HUB_OFFLINE=1 PYTHONPATH="$repo:$project" \
    timeout -k 15 480 "$act_python" -m examples.policy_docker.act_policy --checkpoint "$checkpoint" \
    --max-steps 1200 --policy-hz 30 --ensemble-window 15 "${opts[@]}" "$@" | tee "$run/client.log"
fi
