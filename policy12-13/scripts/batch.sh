#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
grep -qx OK "$root/unit-tests.log"
mkdir -p "$root/runs"
for n in 01 02 03 04 05; do
    run="$root/runs/$n"
    mkdir "$run"
    cp "$root"/{launch-evaluator.sh,monitor.sh,run-candidate.sh,seed42.json} "$run/"
    cp "$root/image-id.txt" "$root/runs/image-id.txt"
    date -u "+Queued episode $n at %FT%TZ"
    while [[ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" ]]; do sleep 10; done
    date -u "+Launching episode $n at %FT%TZ"
    if bash "$run/run-candidate.sh" > "$run/driver.log" 2>&1; then
        date -u "+Episode $n launcher exited at %FT%TZ"
    else
        date -u "+Episode $n infrastructure failure at %FT%TZ"
    fi
done
