# ECM 2027 Cloud Robotics Workstation — Implementation Plan

**Research snapshot:** 7 December 2026. This is a planning document only. No cloud host was accessed or changed. NVIDIA, ECM and AI-tool documentation can change; verify release URLs and the ECM branch/commit immediately before implementation.

## Executive recommendation

Use Ubuntu 24.04 LTS x86_64 if the host is not yet provisioned, a host NVIDIA driver meeting Isaac Sim 6.0.1's documented tested-driver baseline, and the ECM repository's own Python 3.12 virtual environment and `scripts/install_env.sh` as the source of truth. Do not independently upgrade PyTorch, CUDA or Isaac Lab inside that environment. The ECM launch scripts and environment checker are the acceptance path for the first two milestones.

Use a local Windows VS Code client with Remote - SSH. Run Codex CLI on the Ubuntu host inside the project directory as the primary agent. Keep the agents on unprivileged user accounts and use reviewable Git branches/checkpoints. Start with headless/Xvfb simulation; use NVIDIA Isaac Sim WebRTC streaming if visual inspection is needed. Avoid a full remote desktop until a concrete need appears.

Use Codex CLI on the host as the primary coding agent. Antigravity's Windows desktop app has a documented SSH connection mode that runs project agents/terminals on remote Linux; it is a viable GUI alternative. Gemini CLI and Claude Code are optional terminal alternatives. These coding agents overlap, so add them only for a distinct account/model or workflow need.

## 1. Target architecture

```mermaid
flowchart LR
  W[Windows workstation\nVS Code Remote - SSH and/or Antigravity SSH app] -->|SSH key, encrypted connection| U[Ubuntu 24.04 x86_64\nnon-root developer account]
  U --> G[Git checkout + LFS assets\n~/ecm2027/simulation]
  U --> V[Python 3.12 venv\nECM-managed Isaac Sim 6.0.1 + Lab deps]
  V --> N[NVIDIA driver / RTX 5090\nPhysX + RTX sensors]
  V --> X[Xvfb for headless X11\noptional WebRTC streaming]
  U --> A[Codex CLI primary\noptional Gemini / Claude]
  U --> D[Optional Docker policy container\nnot required for initial example policy]
```

**Execution locations:** VS Code UI and Antigravity app UI run on Windows. VS Code Remote - SSH's server/extensions, Antigravity's SSH server/agents, terminals, Python/Git and simulation execute on Ubuntu. Project files remain in the remote checkout. The browser Remote Agents mode is a separate Google-managed environment and is not the workstation GPU host.

## 2. Compatibility and evidence matrix

| Component | Plan / status | Evidence and boundary |
|---|---|---|
| OS | Ubuntu 22.04 or 24.04 x86_64 supported by Isaac Sim 6.0.1; prefer 24.04 for a new host, but ECM's exact tested image is not stated | NVIDIA requirement table; ECM requires Linux x86_64 |
| GPU | RTX 5090 is above NVIDIA's stated “good” RTX 5080 class; **32 GB is below the listed ideal 48 GB**, and some high-sensor/large-scene workloads can exceed it | NVIDIA 6.0.1 requirements list minimum RTX 4080 / 16 GB VRAM, good RTX 5080 / 16 GB, ideal RTX PRO 6000 Blackwell / 48 GB. Actual ECM capacity needs runtime validation |
| RAM / CPU / disk | 64 GB / 16+ cores / NVMe 500 GB–1 TB matches NVIDIA good-to-ideal ranges | NVIDIA lists 64 GB, 16 cores, 500 GB good and 1 TB NVMe ideal |
| Driver | NVIDIA lists Linux **595.58.03** as tested for Isaac Sim 6.0.1. Verify provider GPU passthrough/kernel compatibility before selecting/installing it | Use NVIDIA's supported installer guidance and compatibility checker; do not assume Ubuntu's arbitrary packaged branch is equivalent |
| Python | Python **3.12** for ECM evaluator | ECM README gives `python3.12 -m venv .venv`; policy example also uses 3.12 |
| Isaac Sim | **6.0.1**, ECM install script managed | ECM README explicitly says its installer provides 6.0.1 |
| Isaac Lab | ECM-managed dependency bundle for the ECM milestone. Upstream standalone reference: Isaac Lab 3.0.0-beta2.patch1 updates for Isaac Sim 6.0.1; beta status | Do not overlay the upstream source install on the ECM venv. If separate Lab development is needed, use its matching release in a distinct environment |
| CUDA / cuDNN / PyTorch | Do not install a standalone CUDA toolkit, cuDNN or arbitrary PyTorch wheel by default. First use the ECM installer and NVIDIA runtime. Add toolkit only if a documented native extension/build requires it | Isaac Sim is distributed with its runtime dependencies; ECM's installer owns project dependencies. Exact PyTorch/CUDA pins are determined by installer lock/requirements at the chosen commit |
| Docker / NVIDIA Container Toolkit | Optional for the first two local simulation milestones; needed to build/run the eventual policy image or containerized evaluator path | ECM docs describe the participant policy image, but example policy/control milestone can run client directly. Install the toolkit only after Docker is selected |
| Isaac Sim standalone Python | Use only if needed for separate scripts. Must match Isaac Sim's bundled Python ABI; use `python.sh` / documented Python environment installation rather than system Python | NVIDIA documents Python environment setup separately |

**Version freeze before execution:** record OS image/kernel, `nvidia-smi`, ECM commit SHA, script/requirements hashes, Isaac Sim version, installed Python package freeze and container image digests in `documentation/`. Do not use floating `latest` for reproducible components.

## 3. ECM repository findings

Repository: [rocochallenge/ecm2027_sim_track](https://github.com/rocochallenge/ecm2027_sim_track). Current README identifies Chamber Service, evaluator, teleoperation and replay tools. Local assets include `robofinals/data/assets/Scene/scene04_1.usd`, Galbot robot description and Chamber/Sponge assets. Run Git LFS pull; the checker detects missing LFS objects/pointer files.

Documented evaluator prerequisites: Linux x86_64, Python 3.12, NVIDIA GPU/compatible driver, Git LFS, FFmpeg and X11. The host package list additionally includes build-essential, CMake, pkg-config, GL/EGL/GLX/X11 libraries, Vulkan tools and Xvfb. Setup commands are the project-provided `scripts/install_env.sh`, `requirements/policy-grpc.txt`, and `scripts/check_environment.py`. The repository's installer is the authoritative source for the actual Isaac Sim/Lab/PyTorch package pins: inspect it at the chosen commit before executing.

Documented launch paths:

```bash
# Run from ECM repository root with its venv active.
python scripts/check_environment.py

# Evaluator service; first edit the example config's scene path/device/env count.
./scripts/run_eval_env.sh --remote_protocol=grpc \
  --eval_env_config configs/evaluation/chamber_server.example.json \
  --ipc_host=127.0.0.1 --ipc_port=50000 \
  --eval_record_dir ./eval_result/episodes

# GUI teleoperation requires an X11 session and reachable supported VR controller.
./scripts/run_teleop.sh

# Headless replay/success check for a supplied action recording.
./scripts/run_replay_eval.sh /absolute/path/to/recording.hdf5 action
```

The evaluator is simulator-side; a policy connects as a gRPC client. Do not expose `--ipc_host=0.0.0.0` on a public interface: bind loopback for same-host policy, or bind a private interface and firewall it to the policy host. README documents Python 3.12, grpcio, protobuf and NumPy for its example client. The interface uses 19-D preferred actions (20-D legacy), RGB byte image fields, and one batch entry per environment. Actual policy behavior requires a provided recording or the supplied example policy/client—do not assume a trained official policy/checkpoint is bundled. The initial target here is to launch the official Chamber/Galbot simulation and run the repository-provided example control path, not train a custom model.

Known operational caveats from the repository/docs: assets must be downloaded through LFS; external simulator components/assets may require HTTPS on first startup; `--enable_cameras` enables sensor render but does not create a GUI; the local evaluation scripts are not equivalent to an official scoring release. Validate its current README and scripts again because the repository is actively changing.

## 4. Recommended installation order

1. Provision/inspect Ubuntu and cloud GPU passthrough; capture rollback/snapshot.
2. SSH hardening, base OS security updates, time, disk and non-root user.
3. Install/validate host NVIDIA driver; reboot and confirm 5090 is visible.
4. Install only ECM-listed host dependencies, Git LFS, Python 3.12 and create persistent workspace.
5. Clone ECM at a recorded commit, pull LFS, read all installer/requirements/configs.
6. Create project venv; run ECM installer and gRPC requirement install; environment checker.
7. Launch headless Chamber environment and test the provided example policy/control flow; then add camera rendering checks.
8. Install VS Code Remote - SSH workflow and Codex CLI; add at most one secondary coding agent initially.
9. Add Docker + NVIDIA Container Toolkit only if using image build/evaluator workflow.
10. Add WebRTC streaming for visual observation, or remote desktop only when required.
11. Save validation logs, exact pins, commits and recovery notes.

## Phase 1 — Ubuntu preparation

### Purpose and assumptions

Prepare the OS and persistent unprivileged workspace. Assume a clean Ubuntu 24.04 LTS x86_64 image. On an existing host, first inspect its release/kernel/disk and adapt; do not blindly replace the OS. Commands below are proposed implementation commands, not executed.

```bash
cat /etc/os-release
uname -a
df -h /
free -h
id
sudo apt update
sudo apt install -y git git-lfs build-essential cmake pkg-config \
  libgl1 libegl1 libglx0 libglib2.0-0 libsm6 libice6 libxrender1 \
  libxext6 libxrandr2 libxi6 libxcursor1 libxinerama1 libxkbcommon0 \
  libvulkan1 vulkan-tools ffmpeg xvfb python3.12 python3.12-venv python3.12-dev \
  tmux htop
git lfs install
mkdir -p ~/ecm2027/{simulation,agents,scripts,logs,documentation,experiments,configs}
```

The apt list follows ECM's published list plus Python 3.12/venv/dev and useful operational tools. Avoid Conda initially; Python venv is the repository path. Add Miniforge only for unrelated data science workflows, and never activate it when running ECM scripts. `nvtop` is optional; install from a trusted Ubuntu repository only if available for the OS image, otherwise `nvidia-smi` is enough. Docker and CMake are included because the repository/policy packaging requires build tooling; Docker itself is a later optional phase. No need to separately install CUDA/cuDNN at this stage.

**Expected:** `ls ~/ecm2027` shows seven directories; `git lfs version` prints a version; `python3.12 --version` prints Python 3.12.x. Common issues: Ubuntu image may not provide Python 3.12 package by default; use the provider's supported Ubuntu image/package repositories rather than adding an unverified PPA. Missing apt packages often indicate a wrong OS version/repository; reconcile with the ECM list rather than silently omit libraries.

## Phase 2 — NVIDIA GPU configuration

### Purpose

Install a host driver only after confirming the provider exposes the RTX 5090 to the guest and supports the chosen Ubuntu kernel. NVIDIA's Isaac Sim 6.0.1 tested Linux driver listed is 595.58.03.

Before driver install, record `lspci -nn | grep -i nvidia`, `uname -r`, `ubuntu-drivers devices` and provider instructions. Install the driver using the provider-supported NVIDIA method that meets the Isaac Sim documented tested baseline; reboot in a maintenance window. Do not install a driver inside a simulator container.

```bash
nvidia-smi
nvidia-smi --query-gpu=name,uuid,driver_version,memory.total --format=csv
```

**Expected:** one GPU row, name RTX 5090, 32 GiB-class memory, installed driver shown; `nvidia-smi` reports a CUDA compatibility level. That level is not proof of a separately installed CUDA toolkit. Confirm module loaded with `lsmod | grep nvidia`; `vulkaninfo --summary` should see the NVIDIA Vulkan device if the Vulkan package is installed.

If driver install is unavailable, GPU missing, module build fails after kernel update, or Secure Boot blocks it, stop and resolve provider/kernel/signing support. Do not proceed with CPU fallback and claim RTX validation.

**CUDA/cuDNN/PyTorch:** `nvidia-smi`'s “CUDA Version” reflects driver capability. The ECM installer-selected PyTorch should be validated later with `torch.cuda.is_available()` and `torch.version.cuda`. Install the full CUDA toolkit/cuDNN only if ECM pins or a project native build explicitly calls for it. For containers, NVIDIA Container Toolkit is a distinct host setup and must match the Docker/runtime instructions.

## Phase 3 — Isaac Sim 6.0.1 installation

### ECM-managed route (recommended)

Do not install Isaac Sim separately before inspecting the exact `scripts/install_env.sh` at the pinned ECM commit. ECM says this script supplies 6.0.1 and Isaac Lab dependencies. Keep its venv isolated in `~/ecm2027/simulation/ecm2027_sim_track/.venv` (or the location required by its launcher).

```bash
cd ~/ecm2027/simulation
git clone https://github.com/rocochallenge/ecm2027_sim_track.git
cd ecm2027_sim_track
git rev-parse HEAD
git lfs pull
git lfs ls-files
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
bash scripts/install_env.sh
python -m pip install -r requirements/policy-grpc.txt
python scripts/check_environment.py
```

The `pip install --upgrade pip` line is conventional but should be omitted if the project installer pins/depends on a particular pip; inspect its docs first. Preserve installer output in `~/ecm2027/logs`. Check its contents for download, disk, cache, environment activation assumptions and network egress before running. Never install another torch wheel over the script's choice.

**Expected:** checker exits successfully and reports no missing dependencies/assets. Verify importer and package versions from the active venv; run project checker again after any change. A second, independent Isaac Sim launch check should use the repository's own scripts in Phase 5. Common failures: wrong Python version, LFS pointers, unavailable outbound asset/extension URL, unsupported driver, missing GL/X11/Vulkan library, no disk for downloaded runtime/cache, or venv not active. Fix the root cause; retain complete logs.

NVIDIA's direct workstation/container installations are valid alternatives for other projects, but the ECM-integrated installer is preferred here. Container install is Linux-only and needs NVIDIA Container Toolkit. If using direct workstation Python, follow the 6.0.1 versioned docs exactly; do not combine a direct install and ECM install into one Python environment.

## Phase 4 — Isaac Lab

For the ECM task, validate the Isaac Lab dependencies installed by ECM, not a separate latest checkout. Use `python scripts/check_environment.py` and the environment launch in Phase 5 as acceptance. Pin and record the exact Lab source/commit or package version from ECM's installer/requirements.

If developing standalone Isaac Lab examples, create a **separate** environment and use Isaac Lab `v3.0.0-beta2.patch1`, documented as updated for Isaac Sim 6.0.1. It is a beta release. Install following that tag's instructions, matching the Isaac Sim bundled Python and dependency pins. Do not copy commands from `main` docs blindly; current upstream docs may target later Isaac Sim versions. `import isaaclab` alone is not adequate functional validation; launch one Lab-provided environment, one PhysX step, and a sensor example under the correct release.

## Phase 5 — ECM simulation integration and milestone

### Setup and checker

The Phase 3 clone/install commands and `python scripts/check_environment.py` are the documented environment path. Check config `configs/evaluation/chamber_server.example.json`; make a project-local copy under `configs/` and set correct scene asset path, device (`cuda` where supported), environment count initially 1, and recording path. Keep original example config intact.

### Launch and control

Start evaluator under Xvfb if no X11 display:

```bash
cd ~/ecm2027/simulation/ecm2027_sim_track
source .venv/bin/activate
xvfb-run -a ./scripts/run_eval_env.sh --remote_protocol=grpc \
  --eval_env_config ~/ecm2027/configs/chamber_server.json \
  --ipc_host=127.0.0.1 --ipc_port=50000 \
  --eval_record_dir ~/ecm2027/logs/eval_episodes
```

The current `examples/policy_docker/example_policy.py` is an interface demonstration: it decodes the observation and sends 19-D zero actions with neutral valid quaternions. It is **not a task-solving policy**, and does not guarantee meaningful robot motion/task progress. Use it to prove the gRPC observation/action loop; for the requested “robot can be controlled” milestone, separately run a repository-provided teleoperation action sequence or known recording through `run_replay_eval.sh`, or verify a nonzero example-controller invocation if one exists at the pinned commit. Do not claim task-solving policy success without a documented controller/checkpoint. The repository gives a Docker build command for its policy image: `docker build -f examples/policy_docker/Dockerfile -t ecm27-policy:latest .`; inspect its current entrypoint and host/container network instructions before running it. If policy is containerized, use a private Docker network and reachable service hostname/address.

Verify the simulator starts, robot is present, client sends actions and receives observations, a nonzero known controller changes robot state, and episodes terminate/record. First use `num_envs=1`. Increase only after memory and sensor throughput checks.

**Camera/render check:** configuration may enable camera observations. Confirm nonempty image fields and expected dimensions from policy observations, not merely a visible window. ECM states Galbot has three image streams (head and two wrists); confirm against the chosen commit. For interactive GUI use the documented `--viz kit` path where applicable and omit `--headless`; `--enable_cameras` alone does not enable the GUI. Use a known recording for replay; the wrapper `run_replay_eval.sh` is explicitly headless. Do not append GUI flags to it expecting headless to be undone.

**Expected:** evaluator logs show successful Kit startup, CUDA renderer/device, scene loaded and service listening; example client exchanges observations/actions; logs/recording files are generated. Exact log strings vary by release. Failures: X display (`xvfb-run`), driver/RTX device, incomplete LFS assets, wrong scene path, port conflict, IPC network isolation, policy dimension mismatch, camera VRAM pressure. Keep service loopback-bound on a single host. For a remote policy, use private network/firewall; never open gRPC port broadly.

No custom training is part of this plan. The current repository's example policy demonstrates interface/control; distinguish this from a learned baseline/checkpoint.

## Phase 6 — AI coding agents

### Codex CLI — primary

Install on the Ubuntu host with the official standalone Linux installer (review its current source and organizational policy before running):

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
codex --version
cd ~/ecm2027/simulation/ecm2027_sim_track
codex
```

On first launch choose Sign in with ChatGPT or another offered method. Do not substitute the OpenAI API `openai` CLI. Run from the repository so project file context and Git are local to the host.

Recommended first-use controls: unprivileged account; project-scoped writable workspace; sandbox on; ask before network access, package/system changes or commands outside project; no `sudo` for the agent; review `git diff` before committing. Keep a conservative approval policy in `~/.codex/config.toml` only after confirming supported keys in the installed CLI version. `codex --help`, `codex --version`, and `/permissions` show CLI and active permission state. Avoid hardcoding tokens in config/repo; use official login flow or protected environment injection.

Git workflow:

```bash
git status --short
git switch -c agent/<short-task-name>
# Agent edits in this same checkout. Review:
git diff --check
git diff
```

One agent/editor should own a checkout/branch at a time. For genuinely concurrent work, create separate Git worktrees. Do not have multiple agents edit the same files concurrently.

### Antigravity

The official site advertises desktop downloads for Linux, Windows and macOS. Official Antigravity docs now document **Connect over SSH**: install Antigravity App v2.33.0+ locally, use Windows OpenSSH and an SSH config alias, then connect to 64-bit remote Linux (glibc 2.26+); the app installs its remote server automatically. Remote project files, agents, Git worktrees and terminals run on Ubuntu. Requirements include outbound HTTPS, writable/executable remote `$HOME`, and SSH TCP forwarding enabled (`AllowTcpForwarding yes` or `local`). Authenticate through the app's OAuth flow. This is a valid Windows-local-to-Ubuntu-remote architecture and can share the same checkout with VS Code/Codex, subject to Git conflict discipline. Avoid opening the same files in concurrent agents. Use official download/docs, not community builds. The CLI can also run in a remote SSH terminal per official docs.

Validation: connect to `ecm-gpu`, open the remote project, inspect the `(SSH: ecm-gpu)` status, open its terminal and confirm `uname -a`, current directory and `git status`; authenticate and confirm the agent can read the remote repo. `FORWARDING_PROHIBITED` points to sshd TCP forwarding; `INSTALL_FAILED` check disk, executable `$HOME` and shell startup output; `UNSUPPORTED_HOST` check Linux/glibc architecture.

### Gemini CLI — optional terminal alternative

Official project documents npm installation: Node.js >=20 for production use, then `npm install -g @google/gemini-cli` or `npx @google/gemini-cli`. Authenticate through its supported Google sign-in/API-key flow; choose only one credential mechanism and keep it out of project files. Run from repo root for workspace context. Use the CLI's official sandbox guidance and least-privilege settings. Verify `gemini --version` and interactive startup. This overlaps heavily with Codex/Claude for code edits; install only if it provides a distinct model/account need.

### Claude Code — optional terminal alternative

Official docs support Linux native install (`curl -fsSL https://claude.ai/install.sh | bash`) and authentication with a supported Claude/Anthropic account. Because this is a shell installer, inspect/download via the official documentation and apply organization policy before execution. Verify `claude --version`, login and start from the repo. Use built-in permission controls; deny system paths/secrets, require approval for writes/commands as appropriate, and never run as root. The project tree should be readable/writable only as the normal developer user.

**Agent recommendation:** start Codex CLI + VS Code. Antigravity SSH is a viable optional GUI agent workspace; pilot it with a separate branch first. Evaluate Gemini CLI or Claude Code one at a time. Four coding agents add credential, context, conflict and review overhead without improving the initial simulation validation milestone by default.

### Optional Docker and NVIDIA Container Toolkit

Only add this when preparing/running the policy image or a simulator container. Docker Engine itself is not needed to launch the local ECM environment. The example policy may not need GPU access; install NVIDIA Container Toolkit only when a container needs GPU devices. Commands below follow the official Ubuntu apt repository methods; verify the upstream instructions for the selected Ubuntu point release before execution.

```bash
# Docker Engine repository and packages (Ubuntu)
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo \"${UBUNTU_CODENAME:-$VERSION_CODENAME}\") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker run hello-world

# NVIDIA Container Toolkit apt repository and Docker runtime integration
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
sudo docker run --rm --gpus all ubuntu nvidia-smi
```

**Expected:** `hello-world` exits successfully; GPU test prints RTX 5090 and driver. If only building/running a CPU policy image, Docker Engine validation is enough. If toolkit/runtime fails, check host `nvidia-smi`, toolkit repository setup, Docker runtime configuration and restart; don't alter host driver from inside the container. Keep image build context narrow, pin base image digests and avoid embedding tokens.

## Phase 7 — VS Code Remote - SSH (Windows client)

1. Install current stable VS Code on Windows and the Microsoft **Remote - SSH** extension locally.
2. Generate a dedicated key in Windows PowerShell: `ssh-keygen -t ed25519 -a 64 -C "ecm2027-workstation"` (protect the private key with a passphrase).
3. Add the public key to the Ubuntu user's `~/.ssh/authorized_keys` through the provider console or established secure access. Set Linux permissions `chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys`.
4. Configure Windows `%USERPROFILE%\.ssh\config`:

```sshconfig
Host ecm-gpu
    HostName <server-address>
    User <linux-user>
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ServerAliveInterval 60
    ServerAliveCountMax 3
```

5. Confirm `ssh ecm-gpu` works. In VS Code: Remote Explorer → connect `ecm-gpu` → open `/home/<linux-user>/ecm2027`.
6. Install Python, Jupyter, C/C++ and Docker extensions **in the remote context** as needed. Git integration uses remote Git. Docker extension is useful only if Docker is installed. Do not install extensions that are unnecessary for this repo.
7. Select interpreter `.../ecm2027_sim_track/.venv/bin/python`; configure debug launch with that interpreter, repository cwd and environment. VS Code's Python debugger runs on Ubuntu and can attach to the remote process; graphics output itself is via stream/display, not the editor.

**Expected:** Remote indicator says SSH host; integrated terminal reports Ubuntu; opening Python selects remote venv; Git changes show remote branch. If connection fails, verify key/authorized_keys permissions, SSH service/firewall, user/home access and provider public/private address. Keep SSH inbound restricted to trusted client IPs or VPN; disable password auth only after key login is confirmed and a recovery path exists.

## Phase 8 — GUI and headless operations

| Mode | Use | Notes |
|---|---|---|
| SSH-only + headless | Best default for long-running evaluation and agent work | Lowest desktop overhead; ECM uses Xvfb because Kit needs X11 in its runtime path. Xvfb provides a virtual display, not a remotely visible desktop. |
| Isaac Sim WebRTC streaming | Recommended visual inspection of Isaac Sim | NVIDIA documents a streaming client and browser viewer/container deployment for headless Isaac Sim. Confirm 6.0.1 stream configuration, ports/codecs and GPU encoder support with versioned docs. Secure access via VPN/SSH tunnel/reverse proxy with authentication; don't expose stream ports publicly. |
| Remote desktop (e.g. supported Ubuntu desktop + NICE DCV or another provider-approved solution) | Full desktop/teleoperation or GUI tools | Adds compositor/display-server GPU memory and CPU load; competing RTX rendering can reduce simulation FPS and consume VRAM. Confirm provider and NVIDIA compatibility; this was not validated for the supplied host. |

For initial reliability use headless Xvfb and SSH. For visual debugging use Isaac Sim's officially documented WebRTC stream. Keep one environment and reduce camera resolution/render load first. The RTX 5090's 32 GB is sufficient for the basic target only subject to actual scene/camera footprint; sensor-heavy runs may hit VRAM limits. Monitor `nvidia-smi` during validation. Do not assume Xvfb creates hardware acceleration: confirm logs report RTX renderer and GPU.

## Per-run backups to GitHub and Google Drive

Treat each simulator launch as a separate run, including retries, failed runs and interrupted runs. Before the launch, commit and push the exact code and configuration to GitHub, then record that commit in a unique UTC run manifest. Give each run a new `runs/<run_id>/` directory; never overwrite a prior attempt.

After each run, preserve the source commit/snapshot, configuration, checkpoint hashes, simulator image digest, seed, manifest, simulation outputs, scores, metrics, event logs, console logs and MP4 fragments in both destinations. GitHub stores the code and run record; use Git LFS for large binary simulation artifacts. Google Drive stores a complete copy of the source snapshot and run bundle in a unique per-run folder using a protected rclone remote. Keep the Drive authorization/config outside Git and restrict folder sharing.

Before a run, verify GitHub LFS per-file limits and remaining storage/bandwidth, Drive capacity and authorization, and enough persistent server storage to stage the bundle. Do not assume GitHub has unlimited LFS capacity; GitHub may retain pointer files without providing payloads after storage/bandwidth limits are reached. If both destinations cannot accept a complete copy, pause before starting the run. After upload, compare the full file inventory and SHA-256 manifest on Drive, and verify that GitHub contains retrievable LFS payloads as well as the code commit and manifest. Retain server-side files until both copies pass verification; never use a deletion-capable sync as the backup operation. Mark failed/interrupted runs as such in the manifest and back them up too.

**VERIFY BEFORE EXECUTION:** GitHub account plan and LFS usage/budget, rclone version and authorized Drive remote/folder, destination quotas, retention/sharing policy, and a restore test from each destination. See the official [GitHub LFS billing documentation](https://docs.github.com/en/billing/concepts/product-billing/git-lfs), [rclone Google Drive backend](https://rclone.org/drive/) and [rclone check documentation](https://rclone.org/commands/rclone_check/).

## Security and permissions

- Use dedicated non-root Linux user; no AI agent gets sudo/root. Keep system installation in a separately administered account/session.
- SSH keys, passphrase-protected private key, inbound firewall restricted to trusted IP/VPN, no public simulator gRPC endpoint.
- Secrets via provider/OS secret store or protected user environment; never commit `.env`, API tokens, SSH keys or credentials. Add local secret files to `.gitignore`; verify `git status` before commit.
- Restrict agents' writable roots to project checkout; require approval for host package installs, arbitrary network calls, destructive commands and paths outside checkout. Inspect agent diffs and command requests.
- One agent per checkout/branch; use worktrees for parallel changes. Commit small checkpoints; tag known-good environment metadata.
- Docker daemon access is effectively root-equivalent on many Linux configurations. Avoid adding ordinary agent user to `docker` group unless necessary; use a tightly controlled rootless Docker/Podman setup if compatible, or require an administrator to run image operations. Never pass secrets into build args/image layers.
- Bind evaluator service to loopback for same-host policy. If cross-host, use private networking and source-IP firewall rules; do not rely on obscurity.

## Validation ledger and troubleshooting

Record command, date, exit status, stdout/stderr and versions to `~/ecm2027/logs/` or `documentation/validation.md`.

| Check | Command / expected result | Common failure response |
|---|---|---|
| OS and capacity | `cat /etc/os-release; nproc; free -h; df -h` — supported Ubuntu x86_64, capacity close to assumptions | Reconcile actual host/image before installation |
| GPU detection/driver | `nvidia-smi` — RTX 5090 and driver; 32 GB-class VRAM | Provider passthrough, driver branch, kernel module/Secure Boot |
| CUDA runtime | `nvidia-smi`; later `python -c 'import torch; print(torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_name(0))'` — `True`, RTX 5090 | Wrong venv, wrong torch wheel, driver/runtime mismatch; restore ECM pins |
| ECM environment | `python scripts/check_environment.py` — success/no missing files or packages | LFS pull, installer logs, Python 3.12, outbound HTTPS, libraries |
| Isaac Sim | Use the ECM launch and check startup logs; confirm version 6.0.1, RTX device and loaded scene | Driver, missing assets/cache, X11, wrong Python env |
| Isaac Lab/PhysX | Launch Chamber environment; observe successful reset/step and no import/backend errors | Avoid separate Lab/torch overlay; use ECM pins |
| Camera | Observe nonempty head/wrist RGB data with expected shapes; inspect enabled camera configuration | Ensure sensors enabled; VRAM/render load; `--enable_cameras` is not GUI |
| Headless rendering | Run simulator via `xvfb-run -a`; verify Kit completes rendering and images are produced | Xvfb absent/incorrect display; GPU fallback; camera flag/config |
| Policy control | Run repository example client against service; action/observation round trip, robot state changes, episode/record output | Endpoint/network, action shape 19/20, client deps, policy invocation at pinned revision |
| Codex | `codex --version`, login, repo open, inspect `/permissions` | Official installer/authentication, PATH, unsupported config keys |
| Antigravity | App opens `(SSH: host)`, remote terminal reports Ubuntu, remote Git checkout is visible and agent can read files | Check app version >=2.33.0, OpenSSH, `AllowTcpForwarding`, outbound HTTPS, writable/executable `$HOME`, and glibc >=2.26 |
| Gemini CLI | `node --version` >=20; `gemini --version`; authenticate in project | PATH/global npm prefix, Node version, auth/network |
| Claude Code | `claude --version`; authenticate and start in repo | official native installer/PATH/account; permission deny or API auth issue |
| VS Code Remote | `ssh ecm-gpu`; VS Code remote terminal `uname -a`; remote venv selected | key permissions, firewall, sshd, host key, remote extension install |

## Common errors and recovery sequence

1. **Checker says missing asset/non-USD:** run `git lfs pull`, compare `git lfs ls-files`, verify assets are not pointer text, then rerun checker.
2. **Torch sees no CUDA:** confirm active ECM venv and NVIDIA driver; inspect `torch.version.cuda`; reinstall only the exact ECM-pinned wheel per installer documentation.
3. **Kit fails with display error:** run under `xvfb-run -a` and confirm X11 libraries; for actual image validation enable cameras in config/CLI as documented.
4. **Camera/render fails or OOM:** one environment, lower resolution, stop other GPU workloads, monitor memory; do not label policy as validated until images are nonempty.
5. **RPC cannot connect:** local service/client both use loopback; container network's loopback is separate. Use shared private Docker network/service hostname when containerized.
6. **Agent modifies wrong environment:** check `which python`, `python -V`, `git status`, branch and venv before commands. Revert via reviewed Git changes only; do not let an agent repair system drivers.

## Final implementation checklist

- [ ] Confirm Ubuntu/kernel and provider RTX 5090 passthrough; snapshot/recovery plan exists.
- [ ] Install/verify Isaac Sim 6.0.1-tested driver; `nvidia-smi` reports RTX 5090.
- [ ] Install ECM-listed OS libraries, Python 3.12, Git LFS, FFmpeg and Xvfb.
- [ ] Clone ECM and record immutable commit; all LFS assets fetched.
- [ ] Run ECM-managed installer and policy gRPC dependencies in isolated Python 3.12 venv.
- [ ] `scripts/check_environment.py` succeeds; record exact package versions.
- [ ] Chamber Service launches headless with RTX renderer, PhysX and Galbot-Mobile scene.
- [ ] Camera observations render; policy example exchanges actions/observations and controls robot.
- [ ] No custom model training performed as part of setup.
- [ ] VS Code Remote - SSH works with key; Python/debugging/Git use remote venv/checkout.
- [ ] Codex CLI works in project with least-privilege settings; Git branch/diff review workflow established.
- [ ] Secondary agents installed only if needed; Antigravity SSH workflow can open the remote workspace and agent permissions are constrained.
- [ ] Docker/NVIDIA Container Toolkit installed only if policy image workflow is required; Docker privileges restricted.
- [ ] Logs, driver, OS, Git SHA, dependency freeze and known limitations recorded in persistent docs.
- [ ] A unique run manifest, source commit, and full code/simulation backup to GitHub and Google Drive are verified for every attempted run before cleanup or VM destruction.

## Official references

- [Isaac Sim 6.0.1 requirements](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/installation/requirements.html)
- [Isaac Sim 6.0.1 download and release assets](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/installation/download.html)
- [Isaac Sim Python environment installation](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/installation/install_python.html)
- [Isaac Sim container installation](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/installation/install_container.html)
- [Isaac Lab 3.0 release notes](https://docs.nvidia.com/isaaclab/references/release-notes)
- [ECM 2027 simulation repository](https://github.com/rocochallenge/ecm2027_sim_track)
- [OpenAI Codex CLI](https://developers.openai.com/codex/cli/)
- [Google Antigravity](https://antigravity.google/)
- [Antigravity SSH connection guide](https://antigravity.google/docs/ssh/)
- [Gemini CLI](https://github.com/google-gemini/gemini-cli)
- [Claude Code overview](https://docs.anthropic.com/en/docs/claude-code/overview)
- [VS Code Remote - SSH](https://code.visualstudio.com/docs/remote/ssh)
- [NVIDIA Container Toolkit install guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Ubuntu OpenSSH server guide](https://ubuntu.com/server/docs/openssh-server/)

