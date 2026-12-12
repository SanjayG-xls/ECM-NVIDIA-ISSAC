#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
variant="${1:-organizer-reference}"
source_file="${2:-$repo/.ecm-local/demo/organizer-full-reference.hdf5}"
run="$(mktemp -d "$repo/.ecm-local/task5/runs/$(date -u +%Y%m%dT%H%M%SZ)-$variant-XXXXXXXX")"
cp "$source_file" "$run/actions.hdf5"
if [[ -d "$repo/.ecm-local/shader-cache" ]]; then cp -a "$repo/.ecm-local/shader-cache" "$run/shader-cache"; fi
cp "$repo/stage5_disk_install/recorded_replay.py" "$run/recorded_replay.py"
export OMNI_KIT_ACCEPT_EULA=YES OMNI_KIT_ALLOW_ROOT=1 PYTHONUNBUFFERED=1
export PYTHONPATH="$repo/ECM Setup Procedure:$repo/ECM Setup Procedure/vendor/isaaclab_arena"
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
command=(env -u DISPLAY xvfb-run -a timeout -k 15 1800 "$repo/ECM Setup Procedure/.venv/bin/python" -u "$run/recorded_replay.py" --dataset_file "$run/actions.hdf5" --num_envs 1 --replay_mode action --headless --without_image --device cpu --enable_cameras --rendering_mode performance --width 640 --height 480 --layout "$repo/ECM Setup Procedure/robofinals/data/assets/Scene/scene04_1.usd" "--kit_args=--/renderer/multiGpu/enabled=false --/rtx/shaderDb/driverShaderCachePath=$run/shader-cache")
printf '%q ' "${command[@]}" > "$run/command.sh"
printf '\n' >> "$run/command.sh"
printf '{"variant":"%s","classification":"staged action replay","source":"%s","seed":1}\n' "$variant" "$source_file" > "$run/manifest.json"
printf 'No separate autonomous policy process. Stock action replay supplies actions.\n' > "$run/policy.log"
printf '%s\n' "$run"
cd "$repo/ECM Setup Procedure"
set +e
"${command[@]}" > "$run/simulator.log" 2>&1
code=$?
set -e
printf '%s\n' "$code" > "$run/exit_code"
exit "$code"
