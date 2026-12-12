#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project="$repo/ECM Setup Procedure"
for command in git git-lfs ffmpeg ffprobe nvidia-smi xvfb-run; do command -v "$command" >/dev/null; done
nvidia-smi
if [[ ! -x "$project/.venv/bin/python" ]]; then
  if command -v python3.12 >/dev/null; then
    python3.12 -m venv "$project/.venv"
  else
    uv venv --seed --python 3.12 "$project/.venv"
  fi
fi
source "$project/.venv/bin/activate"
export PIP_CONSTRAINT="$repo/reproduction/runtime-lock.txt"
cd "$project"
bash scripts/install_env.sh
python -m pip install -c "$repo/reproduction/runtime-lock.txt" -r requirements/policy-grpc.txt
python -m pip check
python scripts/check_environment.py
cd "$repo"
python scripts/prepare_demo.py
