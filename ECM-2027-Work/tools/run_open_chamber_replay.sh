#!/usr/bin/env bash
set -euo pipefail
umask 077

setup=/root/ecm2027-setup
project="/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure"
example="$setup/open-chamber-action-20261209T160619Z-vNnfJdTX/open_chamber.hdf5"
run=$(mktemp -d "$setup/open-chamber-action-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")
printf 'Replay output directory: %s\n' "$run"

cd "$project"
cp "$example" "$run/open_chamber.hdf5"
cp "$setup/official-assets/source-manifest.json" "$run/asset-provenance.json"
git diff --binary HEAD > "$run/source.patch"
{
  printf 'start_utc=%s\nsource_commit=%s\n' "$(date -u +%FT%TZ)" "$(git rev-parse HEAD)"
  printf 'replay_mode=action\nframes=0:620\nbackup=local_only\n'
} > "$run/manifest.txt"

finish() {
  local status=$?
  printf 'end_utc=%s\nexit_code=%s\n' "$(date -u +%FT%TZ)" "$status" >> "$run/manifest.txt"
  (cd "$run" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 -r sha256sum > SHA256SUMS)
}
trap finish EXIT

kit_args="--no-window --/renderer/multiGpu/enabled=false"
kit_args+=" --/rtx/shaderDb/driverShaderCachePath=$setup/gui-driver-cache-yeuIUVom"
kit_args+=" --/rtx-transient/psoDb/verboseShaderGroupCompilationStats=true"
kit_args+=" --/rtx-transient/psoDb/serializeAllCompiles=true"

env DISPLAY=:1 XDG_RUNTIME_DIR=/run/user/0 OMNI_KIT_ALLOW_ROOT=1 \
  VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json PYTHONUNBUFFERED=1 \
  timeout -k 15 300 bash scripts/run_replay_eval.sh "$run/open_chamber.hdf5" action \
  --enable_cameras --width 640 --height 480 --layout "$project/robofinals/data/assets/Scene/scene04_1.usd" \
  "--kit_args=$kit_args" > "$run/replay.log" 2>&1

.venv/bin/python - "$run/metrics.json" <<'PY'
import json
from pathlib import Path
import sys

metrics_file = Path(sys.argv[1])
result = json.loads(metrics_file.read_text())["chamber_process"]
stage = "1. Lift off chamber top"
score = result["stage_scores"][stage]
print(f"Open chamber: {score}/2 points")
print(f"Score report: {metrics_file}")
print(f"Replay video: {metrics_file.parent / 'isaac_replay_action_action.mp4'}")
if score != 2 or stage not in result["completed_stages"]:
    sys.exit("The evaluator did not credit both chamber-opening points.")
PY
