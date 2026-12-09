#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project="$repo/ECM Setup Procedure"
work="$(realpath -m "${ECM_WORK_DIR:-$repo/.ecm-local}")"
for tool in git ffmpeg ffprobe nvidia-smi xvfb-run; do command -v "$tool" >/dev/null; done
nvidia-smi
mkdir -p "$work"
"$repo/1/restore_lfs.sh"
make_venv() {
  if [[ -x "$1/bin/python" ]]; then return; fi
  if command -v python3.12 >/dev/null; then
    python3.12 -m venv "$1"
  else
    uv venv --seed --python 3.12 "$1"
  fi
}
make_venv "$project/.venv"
(
  cd "$project"
  source .venv/bin/activate
  export PIP_DEFAULT_TIMEOUT="${PIP_DEFAULT_TIMEOUT:-90}" PIP_RETRIES="${PIP_RETRIES:-8}"
  bash scripts/install_env.sh
  python -m pip install -r requirements/policy-grpc.txt
  python -m pip check
  python scripts/check_environment.py
)
make_venv "$work/act-venv"
"$work/act-venv/bin/python" -m pip --timeout 90 --retries 8 install \
  --extra-index-url https://download.pytorch.org/whl/cu128 -r "$repo/1/act-requirements.lock"
"$work/act-venv/bin/python" -m pip check
"$project/.venv/bin/python" "$repo/1/fetch_assets.py" --work-dir "$work" --demo --checkpoint 40000
