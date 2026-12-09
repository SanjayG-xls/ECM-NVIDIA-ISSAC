"""Create a numbered, dated local run shortcut and browser-playable MP4 archive."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", type=int)
    parser.add_argument("run", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--ffprobe", required=True)
    parser.add_argument("--status", required=True)
    args = parser.parse_args()
    run = args.run.resolve(strict=True)
    base = run.parent
    matches = dict(line.split("=", 1) for line in (run / "manifest.txt").read_text().splitlines() if "=" in line)
    start = datetime.fromisoformat(matches["start_utc"])
    name = f"Run-{args.number:02d}_{start:%Y-%m-%d_%H-%M-%S}_UTC"
    local = base / "7" / name
    if not local.is_symlink():
        local.symlink_to(run, target_is_directory=True)
    if local.resolve() != run:
        raise ValueError(f"Unexpected destination for {local}")
    out = args.archive / name
    out.mkdir(exist_ok=True)
    for index, camera in enumerate(("first_person_camera_rgb", "left_hand_camera_rgb", "right_hand_camera_rgb"), 1):
        source, = (run / "episodes").rglob(f"{camera}.mp4")
        target = out / f"{index:02d}-{camera.replace('_rgb', '').replace('_', '-')}.mp4"
        subprocess.run([args.ffmpeg, "-v", "error", "-y", "-i", source, "-map", "0:v:0", "-c", "copy",
                        "-movflags", "+faststart", target], check=True)
        info = subprocess.check_output([args.ffprobe, "-v", "error", "-select_streams", "v:0",
                                       "-show_entries", "stream=duration,nb_frames", "-of", "json", target])
        stream, = json.loads(info)["streams"]
        if float(stream["duration"]) <= 0 or int(stream["nb_frames"]) < 2:
            raise ValueError(f"Unexpected MP4 stream: {target}")
    task = json.loads((run / "metrics.json").read_text())["chamber_process"]
    opening = task["stage_scores"]["1. Lift off chamber top"]
    seconds = task["episode_sim_time_s"]
    checkpoint = Path(matches["checkpoint"]).parent.name
    (out / "README.md").write_text(
        f"# Run {args.number:02d}\n\n"
        f"- Start time {start:%Y-%m-%d %H:%M:%S} UTC\n"
        f"- Outcome {args.status}\n"
        f"- Local opening score {opening}/2 after {seconds:.2f} seconds of simulation\n"
        f"- Checkpoint `{checkpoint}`\n"
        "- Camera files are ordered head, left wrist, right wrist.\n"
    )
    print(f"{name} | {args.status} | {opening}/2 | {seconds:.2f} s")


if __name__ == "__main__":
    main()
