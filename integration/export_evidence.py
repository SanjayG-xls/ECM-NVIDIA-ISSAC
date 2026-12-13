"""Export validated RGB recordings and official metrics from a local run."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess


CAMERAS = ("first_person_camera_rgb", "left_hand_camera_rgb", "right_hand_camera_rgb")


def export(run, output):
    outcome = json.loads((run / "outcome.json").read_text())
    if not outcome["passed"] or outcome["diagnostic_state"]:
        raise ValueError("Evidence export requires a passing, camera-driven run")
    artifacts = {"metrics.json": run / "metrics.json", "outcome.json": run / "outcome.json"}
    if outcome["mode"] == "full":
        metrics = json.loads(artifacts["metrics.json"].read_text())
        if outcome["fixture_seeded_stages"] or metrics["process_score"] != 13 or not all(metrics["points"].values()):
            raise ValueError("Full-service export requires all 13 evaluator points and no fixture")
        root = Path(__file__).resolve().parents[1]
        artifacts.update({
            "telemetry.jsonl": run / "telemetry.jsonl",
            "source_manifest.json": root / "integration/source_manifest.json",
            "stage4_to_stage5_manifest.json": root / "integration/stage4_to_stage5_manifest.json",
            "reproduction.json": run.parent / "reproduction.json",
            "README.md": root / "README.md",
            "run_full_service.sh": root / "run_full_service.sh",
        })
    for path in artifacts.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    episodes = sorted((run / "episodes").glob("*/env_0000/episode_000000"))
    if len(episodes) != 1:
        raise ValueError("Expected exactly one completed episode recording")
    source_dir = episodes[0]
    if outcome["mode"] == "full":
        manifest = json.loads((source_dir / "manifest.json").read_text())
        if manifest["status"] != "complete" or manifest["video_errors"]:
            raise ValueError("Full-service recording is incomplete")
    for name in CAMERAS:
        video = source_dir / f"{name}.mp4"
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=codec_name,duration", "-of", "json", str(video)],
            check=True, capture_output=True, text=True,
        )
        [stream] = json.loads(probe.stdout)["streams"]
        if stream["codec_name"] != "h264" or float(stream.get("duration", 0)) <= 0:
            raise ValueError(f"Unplayable H.264 recording: {video}")
    output.mkdir(parents=True, exist_ok=True)
    for name in (*[f"{camera}.mp4" for camera in CAMERAS], *artifacts):
        if (output / name).exists():
            raise FileExistsError(output / name)
    for name in CAMERAS:
        source = source_dir / f"{name}.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-nostdin", "-i", str(source), "-map", "0:v:0",
             "-c:v", "copy", "-movflags", "+faststart", str(output / source.name)],
            check=True,
        )
    for name, source in artifacts.items():
        shutil.copy2(source, output / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.run, args.output)


if __name__ == "__main__":
    main()
