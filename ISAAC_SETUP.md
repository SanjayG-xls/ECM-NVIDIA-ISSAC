# ECM 2027 Isaac Sim setup on Vast

Use a Linux x86-64 Vast image with an NVIDIA RTX GPU, working NVIDIA driver and Vulkan, Ubuntu glibc 2.35 or newer, and enough free disk for Isaac Sim, PyTorch and the assets. This setup ran on an RTX 4090 with driver 580.105.08. Check the driver supplied by the new instance. The setup uses the existing driver and requires no Docker daemon. [NVIDIA Isaac Sim 6.0.1 Python installation](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/installation/install_python.html)

## 1. Install host utilities and clone

Install the host tools on an Ubuntu image where you have package-manager access. Run as root or prefix the package commands with `sudo`.

```bash
nvidia-smi
ldd --version | head -n 1
apt-get update
apt-get install -y git git-lfs build-essential cmake pkg-config curl ca-certificates \
  libgl1 libegl1 libglx0 libglib2.0-0 libsm6 libice6 libxrender1 libxext6 \
  libxrandr2 libxi6 libxcursor1 libxkbcommon0 libvulkan1 vulkan-tools \
  ffmpeg xvfb xauth iproute2 zstd
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/SanjayG-xls/ECM-NVIDIA-ISSAC.git
cd ECM-NVIDIA-ISSAC
```

Have `python3.12` with its venv module available or install `uv` using the [official uv instructions](https://docs.astral.sh/uv/getting-started/installation/). The setup uses `uv` to provision Python 3.12 if `python3.12` is unavailable. On Ubuntu 24.04 the GLib package may be named `libglib2.0-0t64`.

## 2. Run the setup

```bash
bash 1/setup.sh
```

The script fetches the fork's missing Git LFS scene files from the organizer's upstream, verifies the objects and materializes the files. It then runs the project's official `scripts/install_env.sh` in a dedicated Python 3.12 environment to install Isaac Sim **6.0.1**, CUDA 13 PyTorch, and the pinned Isaac Lab **`28a37cecdd433c22d9eabd6a5954add9f13a8951`** with the repository's compatibility patch. It installs the gRPC requirements and runs `pip check` and `scripts/check_environment.py`. A separate locked Python 3.12 environment runs LeRobot ACT with the CUDA 12.8 PyTorch wheels used in the experiments.

The script verifies the organizer checkpoint and demonstration by size and SHA-256, then builds the 620-step replay input locally. The upstream dataset and base checkpoints are downloaded from their pinned Hugging Face revisions. Use `ECM_WORK_DIR=/absolute/path` consistently for setup and launchers if you want to place downloads, the ACT environment and run outputs outside the checkout. The default is the ignored `.ecm-local/` directory.

If Apt is unavailable, use a Vast image that includes the required utilities. If the installer reports a package or driver failure, resolve the actual preflight error before launching the simulator.

## 3. Open Isaac or run ECM

Review the NVIDIA Omniverse EULA. If you accept it, set the following in the terminal before starting headless tests. Isaac may prompt interactively during its first desktop launch.

```bash
export OMNI_KIT_ACCEPT_EULA=YES
```

To open the plain Isaac Sim GUI from a desktop or VNC terminal:

```bash
source "ECM Setup Procedure/.venv/bin/activate"
isaacsim --allow-root   # Omit --allow-root when running as a normal user.
```

To open the Galbot keyboard task with the saved robot POV setup:

```bash
bash 1/run_ecm.sh gui
```

To verify the configured simulator, cameras and policy from the repository root:

```bash
bash 1/run_ecm.sh smoke      # Official example client and three camera frames
bash 1/run_ecm.sh replay     # Organizer actions. Expected local opening score 2/2
bash 1/run_ecm.sh act        # Autonomous ACT baseline
bash 1/run_ecm.sh bimanual   # Earlier ACT-based two-arm experiment
bash 1/run_ecm.sh vision     # Camera-guided geometric two-arm opening
ECM_SERIALIZE_SHADER_COMPILES=0 bash 1/run_ecm.sh vision --extract --robust-align
ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 bash 1/run_ecm.sh vision --extract --park-lid --robust-align
```

Run one command at a time. Headless modes use the current X11 display or start Xvfb when `DISPLAY` is empty. On images with a standard NVIDIA Vulkan manifest, the launcher selects it for its own processes when no Vulkan override is set. It also creates a local RTX shader cache. First startup can take longer while shaders compile. For a visual desktop use your configured VNC session and check `DISPLAY` in that terminal.

Run directories contain simulator logs, the run configuration, metrics and recordings when the evaluator produces them. A smoke run sends 12 interface test commands. Replay uses recorded actions. The earlier ACT-based experiment reached **1/2**. The geometric vision policy earned **2/2** on seed 1 in Run 19, with both tools visible against the lid during the shared lift. See [the newer results and reproducibility notes](9/).

The `--extract` run continues through the right-hand disk grasp and retreat. The launcher checks for a settled disk hold and requires both opening points and the extraction point. It archives finished tests in `10-task2/` (or `$ECM_WORK_DIR/recordings/` for a custom work directory), with numbered `SUCCESS` or `FAILURE` names, available camera videos, and an `index.csv`.

With `--park-lid`, the policy pushes the lid to the upright hinge stop and checks the head camera after withdrawing both wrists. The right-hand extraction begins once the lid stays upright on its own.

The parked-lid trial raises the left wrist before crossing the tray. Its local diagnostic trace records the lid and four side-link angles. In seed-42 Run 90, the lid and side links matched the organizer's open configuration before release, but the lid fell as the left wrist retreated. The policy stopped before extraction.

Run the combined hands-free opening, extraction, and tray placement policy in one simulator episode with `bash 1/run_tasks_1_to_3.sh`. With headless license acceptance set as above, this records all three cameras and requires the local evaluator to award all four points. The policy stops if it cannot verify enough clearance for extraction.

## 4. Restore the private run files if needed

GitHub holds the code, instructions, numbered movie folders and the fitted action-head update. The original sensor logs, raw HDF5 outputs and other local run artifacts are in the private archive below. Download the archive and its checksum **before** deleting the current instance. Use the SSH host and port shown in the Vast dashboard.

```bash
scp -P SSH_PORT root@SSH_HOST:/root/ecm2027-setup/private-export/ECM-2027-private-run-data-2026-12-09.tar.zst .
scp -P SSH_PORT root@SSH_HOST:/root/ecm2027-setup/private-export/ECM-2027-private-run-data-2026-12-09.tar.zst.sha256 .
sha256sum -c ECM-2027-private-run-data-2026-12-09.tar.zst.sha256
```

On the replacement machine, unpack to a directory of your choice with `tar --zstd -xf ECM-2027-private-run-data-2026-12-09.tar.zst -C /path/to/existing/directory`. The archive is optional for the setup and replay above. For the exact archived replay input, pass its path in `ECM_REPLAY_SOURCE` to `1/run_ecm.sh replay`.

Folder index [1–9 and their contents](FOLDERS.md). Push history [PUSH_LOG.md](PUSH_LOG.md).

The private export also contains an optional **87 MB** `ECM-2027-scene-lfs-objects.tar.zst` and its SHA-256. If access to the organizer's LFS is interrupted, download both files from the same SSH directory, verify the archive, then unpack it into the freshly cloned repository root before rerunning setup:

```bash
sha256sum -c /path/to/ECM-2027-scene-lfs-objects.tar.zst.sha256  # Run from the directory containing the archive
tar --zstd -xf /path/to/ECM-2027-scene-lfs-objects.tar.zst -C /path/to/ECM-NVIDIA-ISSAC
```

See [clean checkout verification](1/verification/) for the observed recovery results.
