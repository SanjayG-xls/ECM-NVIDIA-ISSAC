#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project="$repo/ECM Setup Procedure"
python="$project/.venv/bin/python"
mode="${1:-headless}"
case "$mode" in
    headless)
        wrapper=recorded_rtx_replay.py
        launcher=(env -u DISPLAY xvfb-run -a)
        display_args=(--headless)
        ;;
    visible)
        wrapper=recorded_vnc_replay.py
        launcher=()
        display_args=(--viz kit --first_person_view)
        ;;
    *)
        printf 'Usage: %s [headless|visible]\n' "$0" >&2
        exit 2
        ;;
esac
"$python" "$repo/scripts/prepare_demo.py"
mkdir -p "$repo/.ecm-local/runs"
run="$(mktemp -d "$repo/.ecm-local/runs/full-rtx-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX")"
cp "$repo/.ecm-local/demo/organizer-full-reference.hdf5" "$run/actions.hdf5"
cp "$repo/scripts/$wrapper" "$run/recorded_replay.py"
export PYTHONPATH="$project:$project/vendor/isaaclab_arena"
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
export PYTHONUNBUFFERED=1
if [[ $EUID -eq 0 ]]; then export OMNI_KIT_ALLOW_ROOT=1; fi
command=("${launcher[@]}" timeout -k 15 5400 "$python" -u "$run/recorded_replay.py" --dataset_file "$run/actions.hdf5" --num_envs 1 --replay_mode action "${display_args[@]}" --without_image --device cpu --enable_cameras --rendering_mode performance --width 640 --height 480 --layout "$project/robofinals/data/assets/Scene/scene04_1.usd" "--kit_args=--/renderer/multiGpu/enabled=false --/rtx/shaderDb/driverShaderCachePath=$run/shader-cache")
printf '%q ' "${command[@]}" > "$run/command.sh"
printf '\n' >> "$run/command.sh"
printf 'Run directory %s\n' "$run"
cd "$project"
set +e
"${command[@]}" > "$run/simulator.log" 2>&1
status=$?
set -e
printf '%s\n' "$status" > "$run/exit_code"
exit "$status"
