#!/usr/bin/env bash
set -euo pipefail
out="$(cd "$(dirname "$0")" && pwd)"
port=51057
image="$(cat "$out/../image-id.txt")"
container="ecm-galbot-candidate11-$(basename "$out")"
recorder="$out/../../../record_isaac_window.py"
if [[ -e "$out/evaluator.pid" ]]; then
    printf 'The output directory already contains a launch attempt.\n' >&2
    exit 1
fi
if [[ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" ]]; then
    printf 'The GPU is currently running another compute process.\n' >&2
    exit 1
fi
mkdir -p "$out/xdg-runtime"
sudo -n chown root:root "$out/xdg-runtime"
sudo -n chmod 700 "$out/xdg-runtime"
bash "$out/launch-evaluator.sh" "$port" > "$out/evaluator.log" 2>&1 &
launcher=$!
cleanup() {
    if [[ -f "$out/evaluator.pid" ]]; then
        sudo -n kill -TERM "$(cat "$out/evaluator.pid")" 2>/dev/null || true
    fi
    if [[ -f "$out/gui-recorder.pid" ]]; then
        sudo -n kill -TERM "$(cat "$out/gui-recorder.pid")" 2>/dev/null || true
    fi
    if docker inspect "$container" >/dev/null 2>&1; then
        docker stop --timeout 5 "$container" >/dev/null || true
    fi
}
trap cleanup EXIT
window=
for ((attempt=0; attempt<360; attempt++)); do
    kill -0 "$launcher" 2>/dev/null || exit 1
    if grep -q "\[grpc_policy\] listening on" "$out/evaluator.log"; then
        evaluator_pid="$(cat "$out/evaluator.pid")"
        windows=$(sudo -n env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority xwininfo -root -tree |
            awk '/"Isaac Lab [0-9]/ {print $1}')
        for id in $windows; do
            info="$(sudo -n env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority xprop -id "$id" _NET_WM_PID)"
            if [[ "${info##* }" == "$evaluator_pid" ]]; then
                window="$id"
                break
            fi
        done
    fi
    [[ -n "$window" ]] && break
    sleep 1
done
test -n "$window"
size="$(sudo -n env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority xwininfo -id "$window")"
read -r width height < <(awk '/Width:/{w=$2} /Height:/{h=$2} END{print w,h}' <<< "$size")
sudo -n env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority bash -c     'echo "$$" > "$1/gui-recorder.pid"; exec /usr/bin/python3 "$2" "$3" "$4" "$5" "$1/isaac-gui-seed42.mp4"'     bash "$out" "$recorder" "$window" "$width" "$height" > "$out/gui-recording.log" 2>&1 &
gui_launcher=$!
for ((attempt=0; attempt<30; attempt++)); do
    kill -0 "$gui_launcher" 2>/dev/null || exit 1
    [[ -s "$out/isaac-gui-seed42.mp4" ]] && break
    sleep 1
done
test -s "$out/isaac-gui-seed42.mp4"
docker run --detach --rm --name "$container" --network host -e "ECM27_EVAL_ENDPOINT=127.0.0.1:$port" "$image" > "$out/container-id.txt"
docker logs --follow "$container" > "$out/policy.log" 2>&1 &
bash "$out/monitor.sh" "$container" > "$out/monitor.log" 2>&1
wait "$launcher" || true
wait "$gui_launcher" || true
kitlog="$(sed -n 's/.*Logging to file: //p' "$out/evaluator.log" | head -1)"
if [[ -n "$kitlog" ]]; then
    sudo -n cp "$kitlog" "$out/isaac-kit.log"
fi
trap - EXIT
