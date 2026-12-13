#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ECM_SEED="${ECM_SEED:-42}"
export ECM_SERIALIZE_SHADER_COMPILES="${ECM_SERIALIZE_SHADER_COMPILES:-0}"
export ECM_POLICY_TIMEOUT="${ECM_POLICY_TIMEOUT:-2100}"
export ECM_VISION_POLICY_DIR="$repo/ECM Setup Procedure/examples/policy_docker"
packing=(--pack)
if [[ "${1:-}" == --extraction-only ]]; then
  packing=()
  shift
fi
exec bash "$repo/1/run_ecm.sh" vision --extract --park-lid "${packing[@]}" --robust-align --max-steps 2800 "$@"
