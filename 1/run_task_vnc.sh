#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
task="${1:?Specify task 1, 2, or 3}"
shift
case "$task" in
  1) options=() ;;
  2) options=(--extract --precision-grasp) ;;
  3) options=(--pack --precision-grasp) ;;
  *) printf 'Expected task 1, 2, or 3.\n' >&2; exit 2 ;;
esac
if ! xdpyinfo >/dev/null 2>&1; then
  printf 'Run this from a terminal on the VNC desktop with a working X11 display.\n' >&2
  exit 2
fi
export ECM_WORK_DIR="${ECM_WORK_DIR:-$repo/11/vnc-task-$task}"
export ECM_SHADER_CACHE="${ECM_SHADER_CACHE:-$repo/.ecm-local/shader-cache}"
export ECM_SEED="${ECM_SEED:-42}" ECM_SERIALIZE_SHADER_COMPILES=0
export ECM_POLICY_TIMEOUT="${ECM_POLICY_TIMEOUT:-1800}"
export ECM_VISION_POLICY_DIR="$repo/10-task2/run31-policy"
export ECM_PREVIEW_DISPLAY="$DISPLAY"
export ECM_PREVIEW_XAUTHORITY="${XAUTHORITY:-$HOME/.Xauthority}"
exec env -u DISPLAY bash "$repo/1/run_ecm.sh" vision --robust-align --max-steps 2200 --preview "ECM Task $task | Live cameras" "${options[@]}" "$@"
