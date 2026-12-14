"""Display evaluator time on VNC and summarize the run in a live log."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
import tkinter as tk

out = Path(sys.argv[1])
root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.geometry("+20+685")
label = tk.Label(root, font=("DejaVu Sans Mono", 13, "bold"),
                 fg="white", bg="#172536", padx=12, pady=8)
label.pack()
start = time.monotonic()
sim = 0.0
stage = 1
phase = "Opening chamber"
score = 0
step = 0
heartbeat = 0.0
streams = {}
points = set()

def clock(seconds):
    minutes, seconds = divmod(seconds, 60)
    return f"{int(minutes):02d}:{seconds:05.2f}"

def record(message):
    stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"{stamp} UTC | sim {clock(sim)} | wall {clock(time.monotonic()-start)}"
          f" | Stage {stage} | {score:02d}/13 | {message}", flush=True)

def lines(path):
    if not path or not path.is_file():
        return
    handle = streams.setdefault(path, None)
    if handle is None:
        handle = streams[path] = path.open()
    while True:
        offset = handle.tell()
        line = handle.readline()
        if not line.endswith("\n"):
            handle.seek(offset)
            break
        yield line.strip()

def update():
    global phase, stage, sim, score, step, heartbeat, start
    event_path = next(out.glob("episodes/*/env_0000/episode_000000/events.jsonl"), None)
    for line in lines(event_path):
        event = json.loads(line)
        sim = event.get("sim_time_s", sim)
        step = event.get("step", step)
        kind = event["type"]
        if kind == "episode_started":
            elapsed = datetime.now(timezone.utc) - datetime.fromisoformat(event["utc"])
            start = time.monotonic() - elapsed.total_seconds()
        if kind.startswith("episode_"):
            record(kind.replace("_", " ") + (f" ({event['reason']})" if event.get("reason") else ""))
        if kind == "score_point":
            key = event.get("point") or event.get("key") or event.get("name")
            if key and event.get("earned", True):
                points.add(str(key))
            score = int(event.get("process_score", event.get("total_score", len(points) or score)))
            if key:
                record(f"Evaluator award · {key}")
    metrics_path = out / "metrics.json"
    if metrics_path.is_file():
        try:
            current = json.loads(metrics_path.read_text())["chamber_process"]["process_score"]
        except (OSError, ValueError, KeyError):
            pass
        else:
            if current != score:
                score = current
                record("Evaluator score updated")
    for line in lines(out / "policy.log"):
        match = re.match(r"Tail transition: stage=(\d) state=(\w+) phase=(\w+)", line)
        if match:
            number, state, motion = match.groups()
            stage = int(number)
            phase = (state if motion == "None" or motion.isdecimal() else motion).replace("_", " ").lower()
            record(phase)
        elif match := re.match(r"lid policy step \d+: (.+)", line):
            name = match[1]
            if any(word in name for word in ("disk", "tab")):
                stage = 2
            if any(word in name for word in ("pack", "box")):
                stage = 3
            phase = name.replace("_", " ")
            record(phase)
        elif line.startswith(("Policy hold", "Parking recovery", "Extraction retry",
                              "Extraction failed", "Grasp ", "Wipe trace")):
            record(line)
            if line.startswith("Policy hold"):
                phase = "Hold"
    if time.monotonic() >= heartbeat:
        record(f"{phase} | evaluator step {step}")
        heartbeat = time.monotonic() + 15
    label.configure(text=f"SIM {clock(sim)} / 15:00   Stage {stage}   {score}/13   {phase}")
    root.lift()
    monitor = out / "monitor.log"
    if monitor.is_file() and "Owned evaluation processes stopped" in monitor.read_text():
        record("Run stopped · see official score or interrupted event")
        root.after(500, root.destroy)
    else:
        root.after(500, update)

record("Official ECM seed 42 · merged Stage 6 Docker")
update()
root.mainloop()
