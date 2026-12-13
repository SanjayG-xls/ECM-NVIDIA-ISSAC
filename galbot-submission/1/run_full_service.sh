#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ECM_WORK_DIR="${ECM_WORK_DIR:-$repo/demonstration/full-service}"
export ECM_PORT="${ECM_PORT:-51036}"
export ECM_STARTUP_TIMEOUT="${ECM_STARTUP_TIMEOUT:-1800}"
export ECM_STEP_TIMEOUT="${ECM_STEP_TIMEOUT:-600}"
export ECM_POLICY_TIMEOUT="${ECM_POLICY_TIMEOUT:-7200}"
if [[ ! -x "$repo/ECM Setup Procedure/.venv/bin/python" ]]; then
  if [[ $EUID -ne 0 ]] && sudo -n test -x "$repo/ECM Setup Procedure/.venv/bin/python"; then
    exec sudo -n env ECM_SEED="${ECM_SEED:-42}" ECM_STEP_TIMEOUT="$ECM_STEP_TIMEOUT" ECM_WORK_DIR="$ECM_WORK_DIR" ECM_PORT="$ECM_PORT" ECM_POLICY_TIMEOUT="$ECM_POLICY_TIMEOUT" ECM_STARTUP_TIMEOUT="${ECM_STARTUP_TIMEOUT:-1800}" OMNI_KIT_ACCEPT_EULA="${OMNI_KIT_ACCEPT_EULA:-YES}" bash "$0" "$@"
  fi
  echo "Isaac Python is inaccessible. Check the shared runtime path." >&2
  exit 2
fi
export OMNI_KIT_ACCEPT_EULA="${OMNI_KIT_ACCEPT_EULA:-YES}"
export OMNI_KIT_ALLOW_ROOT=1
export ROBOFINALS_EVAL_CPU_THREADS="${ROBOFINALS_EVAL_CPU_THREADS:-8}"
export VK_ICD_FILENAMES="${VK_ICD_FILENAMES:-/usr/share/vulkan/icd.d/nvidia_icd.json}"
export PYTHONPATH="$repo:$repo/ECM Setup Procedure/vendor/isaaclab_arena:$repo/ECM Setup Procedure"
export PYTHONUNBUFFERED=1
run="$ECM_WORK_DIR/continuous-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$ECM_WORK_DIR"
printf '%s\n' "$run" > "$ECM_WORK_DIR/latest-run.txt"
printf 'Run directory %s\n' "$run"
cd "$repo/ECM Setup Procedure"
exec xvfb-run -a .venv/bin/python -u -m integration.run_local \
  --mode full --seed "${ECM_SEED:-42}" --output "$run" \
  --guarded-push --guarded-compliance --allow-lid-load --record --render-every 1 \
  --max-steps 30000 --headless --enable_cameras --viz none \
  --experience isaaclab.python.headless.rendering.kit \
  --kit_args="--/rtx/shaderDb/driverShaderCachePath=$ECM_WORK_DIR/shader-cache --/rtx-transient/psoDb/serializeAllCompiles=false --no-window --/renderer/multiGpu/enabled=false --/app/asyncRendering=false --/app/asyncRenderingLowLatency=false --/omni/replicator/asyncRendering=false --/exts/isaacsim.core.throttling/enable_async=false" "$@"
