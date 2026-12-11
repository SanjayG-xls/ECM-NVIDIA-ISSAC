# ECM Chamber Service simulation and full-head reproduction

This package contains the Galbot simulator runtime, robot and chamber assets, organizer demonstration download recipe, dependency constraints and the exact recording wrapper that produced `reproduction/videos/full-head.mp4` on the source server. The video SHA-256 is `b54557150b3273c3a2e91f8a885a299a40e89b04fbb3b510b62597a3fd22645c`.

The recording is the organizer's full 3958-action demonstration replay through Isaac Sim 6.0.1. It is a reference trajectory with a recorded initial state. The original process completed the robot trajectory and recorded all 3958 frames in each camera, then was killed during post-run export before final evaluator metrics were saved. The separate earlier non-camera replay scored wiping 2/6 and replacement 0/2 because the four wall-wiping prerequisites were missing. These results do not establish an autonomous Task 5 policy or validated disk seating.

## Install on another PC

Use Linux x86-64, Python 3.12, an NVIDIA RTX GPU with working Vulkan and a driver compatible with CUDA 13, and at least 60 GB free disk. The source machine used Ubuntu 22.04, driver 580.105.08 and a 16 GB RTX 4060 Ti. CPU execution drives physics while the GPU renders cameras. Other hardware can change physical replay results.

Install the system prerequisites with your machine administrator account.

```bash
sudo apt-get update
sudo apt-get install -y git git-lfs build-essential cmake pkg-config curl ca-certificates \
  libgl1 libegl1 libglx0 libglib2.0-0 libsm6 libice6 libxrender1 libxext6 \
  libxrandr2 libxi6 libxcursor1 libxinerama1 libxkbcommon0 libvulkan1 vulkan-tools \
  ffmpeg xvfb xauth iproute2
```

Have `python3.12` with venv support available, or install `uv` using its official installer. From a normal clone of this repository, run the following.

```bash
bash scripts/setup.sh
```

The setup uses `ECM Setup Procedure/.venv`, the repository's existing installer, pinned Isaac Lab commit `28a37cecdd433c22d9eabd6a5954add9f13a8951` and its compatibility patch. `reproduction/runtime-lock.txt` constrains package versions captured from the source environment. The materialized assets are included in Git. The 34 MB organizer archive is downloaded from its pinned revision and verified against its published size and SHA-256. Only its HDF5 episode is extracted. The complete dataset is unnecessary for this replay.

## Run the full-head reference

Review and accept the NVIDIA Omniverse EULA before setting the environment variable.

```bash
export OMNI_KIT_ACCEPT_EULA=YES
bash scripts/run_full_head.sh
```

A fresh directory under `.ecm-local/runs/` contains the exact command, input actions, copied original wrapper, simulator log and three camera MP4s. The wrapper uses the original MinimalRendering/textured mode visible in the supplied video. Frame rate is 50 FPS, and a complete 3958-frame video lasts 79.16 seconds. The wall-clock run can take substantially longer. The 3600-second timeout allows more export time than the original 1800-second attempt. Do not equate process completion, recording completion or visible placement with official scoring success.

The original wrapper includes `--record`, which stores the full rollout for export and may use significant RAM. The video streams are encoded incrementally. If post-run export fails, preserve the logs and MP4s. A complete final metrics report requires successful export and shutdown.

To check a resulting video, use these commands with its actual path.

```bash
ffprobe -v error -count_frames -select_streams v:0 \
  -show_entries stream=nb_read_frames,width,height:format=duration -of json RUN/first_person_camera_rgb.mp4
ffmpeg -nostdin -v error -i RUN/first_person_camera_rgb.mp4 -f null -
```

## Provenance and source scope

The simulator is based on `SanjayG-xls/ECM-NVIDIA-ISSAC` commit `505e51fd9df0f5f54b7650908a39a0c7fd28f9fd`. Upstream licenses are preserved under `ECM Setup Procedure/`. All tracked runtime code and required local scene assets are included. `reproduction/original-run/recorded_replay.py` is the exact per-run wrapper. The original command, log, scenario and frame-count record accompany it.

The source checkout contained later teammate edits. Three modified tracked runtime files were restored to the pinned upstream baseline in this package, and the later replay diagnostic delta is stored in `reproduction/current-replay-runtime.patch` for inspection. This patch is not applied. The remaining runtime source was copied from the tracked source tree. No complete source snapshot was taken when the video was generated, so byte-for-byte reconstruction of every original runtime file cannot be guaranteed. `reproduction/source-provenance.json` records that limitation.

`reproduction/simulator-freeze.txt` preserves the source package inventory, including original editable paths for provenance. Setup uses the path-independent `runtime-lock.txt`; it installs editable Isaac Lab packages at the new PC's checkout path.

The deployment package has static compilation, shell syntax and manifest checks. A clean installation and physical replay on another PC remain unverified. Consult `ISAAC_SETUP.md` and `ECM Setup Procedure/docs/` for the upstream environment and interface instructions.

## Full RTX replay and recordings

The following videos capture the same 3,958-action organizer demonstration with RTX lighting. Each recording has 3,958 decoded frames at 640 × 480 and 50 fps, for a duration of 79.16 seconds.

- [Head camera](reproduction/videos/full-head-rendered.mp4)
- [Left wrist](reproduction/videos/full-left-wrist-rendered.mp4)
- [Right wrist](reproduction/videos/full-right-wrist-rendered.mp4)

After setup and the Omniverse EULA step above, run the launcher from this `dev3` directory.

```bash
bash scripts/run_full_rtx.sh
```

To watch live, run this from a terminal on the X11 desktop you use for VNC. The **Live Robot Head Camera** panel in Isaac Lab displays the simulated head camera during the replay.

```bash
bash scripts/run_full_rtx.sh visible
```

The [launcher](scripts/run_full_rtx.sh) selects the [headless recorder](scripts/recorded_rtx_replay.py) or [visible recorder](scripts/recorded_vnc_replay.py). Each run writes its input, command, simulator log, and camera videos to a new directory under `.ecm-local/runs/`. The first run can spend several minutes compiling GPU shaders. Video export is independent of rollout dataset export.
