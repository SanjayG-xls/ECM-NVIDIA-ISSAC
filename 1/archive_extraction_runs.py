"""Save completed extraction tests as numbered camera recordings and results."""

import argparse
import csv
from datetime import datetime, timezone
import fcntl
import json
import math
from pathlib import Path
import re
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory


CAMERAS = {
    "first_person_camera_rgb.mp4": "01-head",
    "left_hand_camera_rgb.mp4": "02-left-wrist",
    "right_hand_camera_rgb.mp4": "03-right-wrist",
}


def parked_lid_trace(run):
    """Summarize the evaluator-only hinge trace after both wrists clear."""
    client_log = run / "client.log"
    if not client_log.is_file():
        return None
    released = re.findall(r"lid policy step (\d+): verify_parked_lid", client_log.read_text())
    if not released:
        return None
    events = sorted((run / "episodes").rglob("events.jsonl"))
    if len(released) != 1 or len(events) != 1:
        return None
    start_seconds = int(released[0]) * .02
    samples = []
    with events[0].open() as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                return None
            if event.get("type") == "local_lid_trace" and event["sim_time_s"] >= start_seconds:
                samples.append((event["sim_time_s"], math.degrees(event["angle_rad"])))
    if not samples:
        return None
    return {
        "start_sim_seconds": samples[0][0],
        "end_sim_seconds": samples[-1][0],
        "minimum_angle_degrees": round(min(angle for _, angle in samples), 2),
        "samples": len(samples),
    }


def extraction_runs(work):
    runs = []
    for manifest in (work / "runs").glob("vision-*/manifest.txt"):
        fields = dict(line.split("=", 1) for line in manifest.read_text().splitlines() if "=" in line)
        if fields.get("mode") != "vision" or "--extract" not in shlex.split(fields.get("policy_args", "")):
            continue
        started = datetime.fromisoformat(fields["start_utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
        runs.append((started, manifest.parent, fields))
    return sorted(runs, key=lambda item: (item[0], item[1].name))


def archive_run(destination, number, started, run, fields, review):
    score_path = run / "metrics.json"
    scores = json.loads(score_path.read_text())["chamber_process"]["stage_scores"] if score_path.is_file() else {}
    opening = scores.get("1. Lift off chamber top")
    extraction = scores.get("2. Extract large part")
    scored = (opening, extraction) == (2, 1)
    exit_code = int(fields["exit_code"])
    success = scored and (review == "held" or (review is None and exit_code == 0))
    parked = "--park-lid" in shlex.split(fields.get("policy_args", ""))
    lid_trace = parked_lid_trace(run) if parked else None
    lid_stayed_up = lid_trace is not None and lid_trace["minimum_angle_degrees"] >= 82
    if parked:
        success = success and lid_stayed_up
    outcome = "SUCCESS" if success else "FAILURE"
    if parked and scored and not lid_stayed_up:
        reason = "The evaluator trace did not confirm an upright lid throughout extraction."
    elif review == "held":
        reason = "Final camera footage confirmed the disk remained held."
    elif review == "lost":
        reason = "Final camera footage did not confirm a retained disk."
    elif not scores:
        reason = "The evaluator did not produce a score."
    elif not scored:
        reason = "The evaluator did not award all three opening and extraction points."
    elif not success:
        reason = "The launcher did not confirm a settled grip."
    else:
        reason = "The launcher passed the score and settled-grip checks."

    name = f"Run-{number:02d}_{started:%Y-%m-%d_%H-%M-%S}_UTC_{outcome}"
    target = destination / name
    if target.exists():
        raise FileExistsError(f"Archive already exists: {target}")
    with TemporaryDirectory(prefix=".recording-", dir=destination) as staging:
        out = Path(staging) / name
        out.mkdir()
        videos = []
        warnings = []
        for camera, label in CAMERAS.items():
            sources = sorted((run / "episodes").rglob(camera))
            if not sources:
                warnings.append(f"No recording for {label}.")
            for index, source in enumerate(sources, 1):
                suffix = f"-episode-{index:02d}" if len(sources) > 1 else ""
                file = out / f"{name}_{label}{suffix}.mp4"
                remux = subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-i", str(source), "-map", "0:v:0",
                     "-c", "copy", "-movflags", "+faststart", str(file)],
                    capture_output=True,
                    text=True,
                )
                if remux.returncode or not file.is_file() or file.stat().st_size < 1024:
                    file.unlink(missing_ok=True)
                    file = file.with_name(f"{file.stem}-original.mp4")
                    shutil.copy2(source, file)
                    warnings.append(f"{file.name} could not be repackaged. The original stream is included.")
                videos.append(file.name)
        for source_name in ("manifest.txt", "metrics.json", "client.log", "server.log"):
            source = run / source_name
            if source.is_file():
                shutil.copy2(source, out / source_name)
        result = dict(number=number, start_utc=fields["start_utc"], seed=fields.get("seed"),
                      outcome=outcome, opening_score=opening, extraction_score=extraction,
                      exit_code=exit_code, reason=reason, source_run=str(run), videos=videos, warnings=warnings)
        if parked:
            result["parked_lid_trace"] = lid_trace
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        out.rename(target)
    print(f"{outcome}: {target}", flush=True)
    return target, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="ECM work directory containing the runs directory")
    parser.add_argument("--reviewed-hold", action="append", default=[], metavar="RUN")
    parser.add_argument("--reviewed-loss", action="append", default=[], metavar="RUN")
    args = parser.parse_args()
    work = args.work.resolve()
    repo = Path(__file__).resolve().parents[1]
    destination = repo / "10-task2" if work == (repo / ".ecm-local").resolve() else work / "recordings"
    destination.mkdir(parents=True, exist_ok=True)
    reviews = dict.fromkeys(args.reviewed_hold, "held") | dict.fromkeys(args.reviewed_loss, "lost")
    ordering = destination / ".run-order.json"
    previous = repo / "7"
    with (destination / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        numbers = json.loads(ordering.read_text()) if ordering.exists() else {}
        existing_numbers = [int(match[1]) for folder in (previous, destination) for path in folder.glob("Run-*")
                            if (match := re.match(r"Run-(\d+)_", path.name))]
        next_number = max([0, *existing_numbers, *numbers.values()]) + 1
        runs = extraction_runs(work)
        for _, run, _ in runs:
            if run.name not in numbers:
                numbers[run.name] = next_number
                next_number += 1
        temp_order = ordering.with_suffix(".tmp")
        temp_order.write_text(json.dumps(numbers, indent=2) + "\n")
        temp_order.replace(ordering)

        completed = {}
        for path in destination.glob("Run-*/result.json"):
            result = json.loads(path.read_text())
            completed[Path(result["source_run"]).name] = (path.parent, result)
        for started, run, fields in runs:
            if "exit_code" not in fields or run.name in completed:
                continue
            completed[run.name] = archive_run(
                destination, numbers[run.name], started, run, fields, reviews.get(run.name)
            )

        fields = ["number", "start_utc", "seed", "outcome", "opening_score", "extraction_score",
                  "camera_recordings", "reason", "folder"]
        index = destination / "index.csv"
        temp_index = index.with_suffix(".tmp")
        with temp_index.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            for folder, result in sorted(completed.values(), key=lambda item: item[1]["number"]):
                writer.writerow(dict(result, folder=folder.name, camera_recordings=len(result["videos"])))
        temp_index.replace(index)


if __name__ == "__main__":
    main()
