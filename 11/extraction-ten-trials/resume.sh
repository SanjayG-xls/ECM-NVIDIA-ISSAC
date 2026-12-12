#!/usr/bin/env bash
set -u
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo" || exit 1
dir="$repo/11/extraction-ten-trials"
for trial in 7 8 9 10; do
  seed=$((42 + (trial-1)%5))
  env -u DISPLAY OMNI_KIT_ACCEPT_EULA=YES ECM_WORK_DIR="$dir" ECM_SHADER_CACHE="$repo/.ecm-local/shader-cache" ECM_PORT=51018 ECM_SEED="$seed" ECM_SERIALIZE_SHADER_COMPILES=0 ECM_POLICY_TIMEOUT=1700 ECM_VISION_POLICY_DIR="$repo/10-task2/run31-policy" bash 1/run_ecm.sh vision --extract --robust-align --max-steps 1600 --precision-grasp > "$dir/trial-$trial-resumed.log" 2>&1
done
