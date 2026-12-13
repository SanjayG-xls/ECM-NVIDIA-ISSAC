#!/usr/bin/env bash
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo"
git lfs install --local
if ! git lfs fsck; then
  git -c lfs.url=https://github.com/rocochallenge/ecm2027_sim_track.git/info/lfs lfs fetch origin HEAD
fi
git lfs checkout
git lfs fsck
git lfs ls-files | awk '$2=="*" {ok++} $2=="-" {missing++} END {printf "LFS files materialized: %d; pointers remaining: %d\n",ok,missing; exit (ok==0 || missing>0)}'
