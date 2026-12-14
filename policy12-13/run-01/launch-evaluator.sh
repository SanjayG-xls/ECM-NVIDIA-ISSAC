#!/usr/bin/env bash
set -euo pipefail
out="$(cd "$(dirname "$0")" && pwd)"
port="${1:?Specify a free localhost port}"
runtime='/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure'
kit_args='--/renderer/multiGpu/enabled=false --/app/window/width=1024 --/app/window/height=768 --/app/asyncRendering=false --/app/asyncRenderingLowLatency=false --/omni/replicator/asyncRendering=false --/exts/isaacsim.core.throttling/enable_async=false'
exec sudo -n env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority XDG_RUNTIME_DIR="$out/xdg-runtime" \
  OMNI_KIT_ALLOW_ROOT=1 OMNI_KIT_ACCEPT_EULA=YES ROBOFINALS_EVAL_CPU_THREADS=4 \
  PYTHON_BIN="$runtime/.venv/bin/python" PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 \
  ECM_LOCAL_LID_TRACE=1 VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/nvidia_icd.json \
  bash -c 'umask 022; cd "$1"; echo "$$" > "$2/evaluator.pid"; exec ./scripts/run_eval_env.sh --viz kit --ipc_port "$3" --eval_env_config "$2/seed42.json" --eval_record_dir "$2/episodes" --eval_metrics_path "$2/metrics.json" --kit_args="$4"' bash "$runtime" "$out" "$port" "$kit_args"
