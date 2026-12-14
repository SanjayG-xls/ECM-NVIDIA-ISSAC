#!/usr/bin/env bash
set -u
out="$(cd "$(dirname "$0")" && pwd)"
container="${1:?Docker container name}"
evaluator_pid="$(cat "$out/evaluator.pid")"
recorder_pid="$(cat "$out/gui-recorder.pid")"
while sudo -n kill -0 "$evaluator_pid" 2>/dev/null; do
    if compgen -G "$out/episodes/*/env_0000/episode_000000/score.json" >/dev/null; then
        date -u '+Official episode score written at %FT%TZ'
        sudo -n kill -TERM "$evaluator_pid"
        break
    fi
    if ! docker inspect --format '{{.State.Running}}' "$container" 2>/dev/null | grep -qx true; then
        date -u '+Policy container exited at %FT%TZ'
        sudo -n kill -TERM "$evaluator_pid"
        break
    fi
    sleep 1
done
while sudo -n kill -0 "$evaluator_pid" 2>/dev/null; do sleep 1; done
sudo -n kill -TERM "$recorder_pid" 2>/dev/null || true
if docker inspect "$container" >/dev/null 2>&1; then
    docker stop --timeout 5 "$container"
fi
date -u '+Owned evaluation processes stopped at %FT%TZ'
