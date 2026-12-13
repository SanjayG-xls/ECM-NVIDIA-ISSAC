#!/bin/bash
set -eu
repo="$(cd "$(dirname "$0")" && pwd)"
run="${1:?Pass a fresh output directory}"
mkdir -p "$run/tmp" "$run/cache"
run="$(cd "$run" && pwd)"
test ! -e "$run/episode" || { echo "Output already contains an episode" >&2; exit 2; }
if [[ -n ${GALBOT_SHADER_CACHE:-} ]]; then
    cp -a "$GALBOT_SHADER_CACHE/." "$run/cache/"
fi
runtime="${GALBOT_RUNTIME:-$repo/ECM Setup Procedure/runtime}"
cd "$runtime" || exit 1
export PYTHONPATH="$repo:$repo/ECM Setup Procedure:$runtime/vendor/isaaclab_arena:$runtime"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export ROBOFINALS_EVAL_CPU_THREADS=8
export ECM27_EVAL_ENDPOINT= OMNI_KIT_ACCEPT_EULA=YES OMNI_KIT_ALLOW_ROOT=1
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json
export TMPDIR="$run/tmp"
status=0
xvfb-run -a "${GALBOT_PYTHON:-/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure/.venv/bin/python}" -u -m integration.run_local --mode full --seed 1 --output "$run/episode" --guarded-push --guarded-compliance --allow-lid-load --record --render-every 1 --max-steps 30000 --headless --enable_cameras --viz none --experience isaaclab.python.headless.rendering.kit "--kit_args=--/rtx/shaderDb/driverShaderCachePath=$run/cache --/rtx-transient/psoDb/serializeAllCompiles=false --no-window --/renderer/multiGpu/enabled=false --/app/asyncRendering=false --/app/asyncRenderingLowLatency=false --/omni/replicator/asyncRendering=false --/exts/isaacsim.core.throttling/enable_async=false" || status=$?
printf '%s\n' "$status" > "$run/exit_code"
exit "$status"
