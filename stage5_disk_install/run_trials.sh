#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project="$repo/ECM Setup Procedure"
export OMNI_KIT_ACCEPT_EULA=YES OMNI_KIT_ALLOW_ROOT=1
export PYTHON_BIN="$project/.venv/bin/python"
for method in guided-descent slow-seat; do
  directory="$repo/.ecm-local/task5/$method"
  cd "$project"
  set +e
  env -u DISPLAY VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json xvfb-run -a timeout -k 15 600 bash scripts/run_replay_eval.sh "$directory/actions.hdf5" action --layout "$project/robofinals/data/assets/Scene/scene04_1.usd" '--kit_args=--/renderer/multiGpu/enabled=false --/rtx/shaderDb/driverShaderCachePath=/root/ECM-NVIDIA-ISSAC/.ecm-local/task5/shader-cache' > "$directory/replay.log" 2>&1
  code=$?
  set -e
  printf '%s\n' "$code" > "$directory/exit_code"
done
