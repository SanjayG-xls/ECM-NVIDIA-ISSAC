# ECM 2027 Cloud Deployment Plan: Docker to SSH

**Purpose:** Plan deployment of the existing ECM 2027 Chamber Service policy to a Vast.ai Ubuntu 22.04 VM with RTX 5090. This is a plan only. No instance was rented and no deployment or system changes were made.

**Plan date:** 2026-12-07  
**Source status:** The active workspace does not contain the project repository, deployment package, simulator archive, or deployment guides. The process log reports commit `6e0b9f1` and the last known pre-cloud state on 2026-12-06. Those details are historical reports, not freshly verified repository contents. The path recorded in that log (`C:\Users\linga\Downloads\Singapore`) is not present for the current Windows user. Complete Phase 0 from the actual checkout/package before acting on any repository-dependent command.

**Verification labels:** Any repository-dependent behavior, path, port, hash, configuration or command not confirmed against the actual checkout is **VERIFY BEFORE EXECUTION**. Any provider feature, price, storage guarantee, port mapping or VM capability is **VERIFY IN SELECTED OFFER**. These labels are gates, not assumed defaults.

## 1. Project overview and current status

The project is an existing Chamber Service policy implementation using a pretrained LeRobot 0.6.1 ACT checkpoint, an observation adapter, action validation, and the official protobuf/gRPC interface. The process log reports prior RTX 4050 inference tests, mock/replay tests, policy variants V0/V1/V2/V5, and an archived deployment package. Official-simulator closed-loop evaluation is still pending; V5 is an offline candidate, not a proven winner.

The target is two isolated runtime containers on an actual Ubuntu VM:

- **Host:** Ubuntu 22.04 VM, NVIDIA host driver, Docker Engine, NVIDIA Container Toolkit, SSH, persistent disk, development tools and optionally Ubuntu Desktop/browser streaming.
- **Simulator container:** official simulator image, physics and camera rendering, with display setup confirmed from the shipped image/configuration. The process log reports that the official server forces non-headless mode in its current deployment path and needs `xvfb-run -a` without livestream; verify this against the actual package before use.
- **Policy container:** existing project Docker image with ACT checkpoint, preprocessing override, observation adaptation, action validation and the policy-side gRPC component. Confirm from the source whether this component is a client or server; the official evaluator protocol's connection direction must be followed.
- **Connection:** official gRPC protocol between the containers on a Docker network. The port, bind address, network name, health checks and startup behavior must come from the actual checked-in configs/scripts. They are not asserted here.

Keep containers separate because they have different responsibilities, dependencies, lifecycle and logs. Start and validate the simulator service first, then start the policy client/server according to the repository's actual protocol and scripts. On shutdown, stop the policy workload cleanly first, then the simulator. Preserve per-container logs. Do not invent a port or assume that a simulator container provides the policy runtime.

## 2. Source inventory and status

| Item | Last-known value from request/process log | Current verification |
|---|---|---|
| Project commit | `6e0b9f1` | **VERIFY BEFORE EXECUTION:** Not available to inspect locally; confirm with `git rev-parse HEAD` |
| Policy archive | `deployment/ecm27_policy_package.tar.gz`, SHA-256 `0452efcbead4c809c8582ec3052e4932821b5252f1862b9534fd6a8fc9d95652`, about 182.73 MiB | **VERIFY BEFORE EXECUTION:** Not present in this workspace |
| Simulator archive | `robofinals_ecm2027-chamber-service-1fd0e3ea9.tar.gz`, 14.98 GiB, SHA-256 `f8973cdc5e0ff98b67d82ad3b6e3127e7366b8ab3d665c586deaeb5f70696a69` | **VERIFY BEFORE EXECUTION:** Not present in this workspace |
| Simulator image tag | `robofinals:ecm2027-chamber-service-1fd0e3ea9` | **VERIFY BEFORE EXECUTION:** Reported; inspect archive/image metadata |
| Policy image | Process log reports `ecm27-chamber-policy:latest` built by bootstrap | **VERIFY BEFORE EXECUTION:** Confirm Dockerfile/script and tag |
| Deployment guides | `CLOUD_DEPLOYMENT_GUIDE.md`, `PRE_CLOUD_READINESS_REPORT.md`, `CLOUD_PROVIDER_CHECKLIST.md` | Not present in this workspace |
| Deployment scripts | Listed below | Not present in this workspace |

### Script inventory to verify at Phase 0

The process log says these exist, but their current contents and exact responsibilities cannot be checked until the repository/package is supplied. Do not rely on these role descriptions as a substitute for source inspection.

| File | Last-known reported role / required inspection |
|---|---|
| `scripts/ecm27_cloud.sh` | **VERIFY BEFORE EXECUTION:** Top-level workflow entry point; reported modes: `preflight`, `bootstrap`, `experiments`, `export-results`. Inspect dispatch, confirmation prompts and side effects. |
| `scripts/cloud_preflight.sh` | **VERIFY BEFORE EXECUTION:** Preflight phase. Inspect every host, disk, Docker, image, network and credential check and its pass/fail behavior. |
| `scripts/cloud_bootstrap.sh` | **VERIFY BEFORE EXECUTION:** Bootstrap phase. Process log reports image acquisition/loading, policy image build, CUDA smoke test and initial V0 seed 42 run; verify precisely. |
| `scripts/launch_simulator.sh` | **VERIFY BEFORE EXECUTION:** Simulator container launch. Inspect image, arguments, mounts, display mode, ports, GPU flags and cleanup behavior. |
| `scripts/run_evaluation.sh` | **VERIFY BEFORE EXECUTION:** Evaluation runner. Inspect config selection, seeds, score collection and output location. |
| `scripts/run_experiments.sh` | **VERIFY BEFORE EXECUTION:** Experiment runner. Process log reports comparison order and seed config; verify variants, seeds, resume/overwrite behavior and cost. |
| `scripts/export_results.sh` | **VERIFY BEFORE EXECUTION:** Results export. Inspect included artifacts, destination and overwrite behavior. |
| `chamber_policy/eval_manager.py` | **VERIFY BEFORE EXECUTION:** Evaluation orchestration/reporting; verify state and resume semantics. |
| `scripts/extract_official_scores.py` | **VERIFY BEFORE EXECUTION:** Score extraction; verify official score source and 13-point mapping. |
| `chamber_policy/telemetry.py` | **VERIFY BEFORE EXECUTION:** Telemetry collection; verify metrics and secret handling. |
| `scripts/analyze_eval_run.py` | **VERIFY BEFORE EXECUTION:** Run/failure analysis; verify inputs and whether videos/logs are modified. |
| `scripts/build_deployment_package.py` | **VERIFY BEFORE EXECUTION:** Package assembly; verify file allowlist, manifest and reproducibility. Do not rebuild/overwrite the provided package without approval. |

Read these before execution: `CLOUD_DEPLOYMENT_GUIDE.md`, `PRE_CLOUD_READINESS_REPORT.md`, `CLOUD_PROVIDER_CHECKLIST.md`, then deployment script help/contents, Dockerfiles, configs and manifests. The checked-out source at the recorded commit is the authority. Record missing files and discrepancies; do not infer their behavior.

## 3. Architecture and infrastructure requirements

### Recommended target

These are offer-selection recommendations, not guaranteed requirements until Phase 0 preflight confirms them:

- Genuine Vast.ai VM, Ubuntu 22.04 x86_64, RTX 5090 32 GB.
- 64 GB RAM or more; 16+ CPU cores recommended.
- 250–300 GB persistent/usable disk is a planning recommendation to validate, not a guarantee of sufficiency. Calculate from verified archive sizes, extracted Docker layers, checkpoint, image layers/cache, OS, logs, fragmented MP4 recordings and experiment outputs, plus transfer/extraction headroom. Confirm Docker's actual data-root and available storage before selecting an offer.
- Outbound HTTPS sufficient for package registries, Hugging Face and image sources; bandwidth and transfer time must be checked in the selected offer.
- SSH support, reachable configured ports, VM lifecycle controls and documented data retention.
- Browser desktop only if the selected VM and port configuration support it; SSH remains the primary admin channel.

Vast.ai's published VM announcement distinguishes VM rentals from Docker-based rentals. It describes running Docker inside a VM, says VM templates filter for VM-capable hosts, and notes VM rentals use SSH launch mode, require SSH keys before rental, have slower boot and greater disk overhead, and may have fewer offers. **VERIFY IN SELECTED OFFER:** current VM template, GPU/CPU/RAM/disk/price, port forwarding, persistent storage, stop/restart/destroy semantics, and whether desktop streaming ports are reachable. Never infer VM status merely from an Ubuntu label or host name.

### Rental budget and lifecycle limits

Set these limits before selecting or starting an instance; do not fill them with guessed Vast.ai prices:

- Maximum hourly rental cost (GPU + VM + storage/other metered charges): `________` [currency/hour]
- Maximum total project budget: `________` [currency]
- Maximum paid runtime: `________` [hours]
- Maximum storage/bandwidth/egress budget, if billed separately: `________` [currency]

**VERIFY IN SELECTED OFFER:** displayed rates, billing granularity, disk charges while stopped, bandwidth/egress charges, boot/shutdown billing, and whether stopping, restarting, destroying or migrating preserves each disk. Record a lifecycle matrix for VM root disk, attached/persistent volume, Docker data-root, project files and result backup. Do not rent until the budget fields are approved and a safe stop/restart/destroy plan is understood.

### Vast offer accept/reject checklist

Accept for a test deployment only after confirming each item in the live offer/instance details:

- [ ] The selected template is explicitly Vast VM, not a standard Docker instance.
- [ ] RTX 5090 model and 32 GB GPU memory are confirmed after boot with `nvidia-smi`.
- [ ] Ubuntu 22.04 x86_64 VM and compatible driver path are supported.
- [ ] CPU/RAM/disk meet the measured needs; Docker data-root has room for archive plus extracted layers.
- [ ] Docker data-root location and storage backing are known; total estimated use includes archive + loaded/extracted image + checkpoint + policy image + logs/videos/experiments + headroom.
- [ ] SSH key can be attached at creation; Windows PowerShell can reach the exposed SSH endpoint.
- [ ] Required browser desktop port(s) can be securely forwarded or accessed through a tunnel.
- [ ] Docker Engine + NVIDIA Container Toolkit are supported in the VM; nested Docker is not assumed on an ordinary container rental.
- [ ] Price is understood for GPU, disk, bandwidth and any persistent-volume allocation; lifecycle/data retention behavior is documented.
- [ ] Stop, restart, destroy and migration consequences are understood, including which storage survives each action; record this separately for root disk, attached volume and any external backup.
- [ ] Maximum hourly cost, total budget and paid runtime are set before rental; actual offer rates are within the limits.

Reject if VM status is unclear, GPU passthrough is absent, required disk is ephemeral/undersized, Docker-in-VM is unsupported, required inbound/tunneled access cannot be secured, or total cost/lifecycle is unclear. Prices and availability are dynamic; compare the actual offer at rental time rather than using a fixed estimate in this plan.

### Data flow and safe network model

1. Bring up the official simulator/evaluator component using the project's config and launch script.
2. **VERIFY BEFORE EXECUTION:** from the official simulator interface, policy gRPC code, configs and launch scripts, identify which process initiates the gRPC connection; record the listener's bind address and port, Docker network name/driver, container aliases, and startup/readiness dependencies.
3. Start the policy container on the intended Docker network with only the endpoint needed for the official gRPC connection. Follow the implementation's actual client/server direction and startup dependency.
4. Run smoke validation and then the configured episode.
5. Stop the evaluation/policy process cleanly, collect artifacts, then stop simulator. Keep Docker network private to the host unless the code expressly requires otherwise. Do not publish gRPC ports to the internet. Do not invent a port or bind address.

## 4. Project constraints that must remain true

- Preserve the ACT model's **20-dimensional** output and official adapter. Never truncate it to 19D.
- Use only the nine official observation fields. No privileged simulator state.
- Preserve coordinate transforms and runtime checkpoint preprocessing override (including the CUDA setting override).
- Keep simulator CPU PhysX and GPU camera-rendering configuration, timestep, environment count and task configuration as checked in.
- Keep V0 as the untouched baseline. Treat V5 as an offline candidate, not a proven simulator winner. Keep V1/V2 and other candidates.
- Leave experimental hybrid FSM primitives disabled unless a separate, controlled validation authorizes enabling them.
- Preserve task order and sponge return to the table after wiping all five internal faces.
- Do not change official simulator source. Do not overwrite the original archive, checkpoint, V0 config or prior results.
- A stage passes only with official-simulator evidence. A mock or replay is not a full closed-loop evaluation.
- Do not stop/destroy the instance until results have been backed up and verified.

## 5. Chronological implementation plan

### Phase 0 — Repository audit and readiness verification

**Objective:** Recover the actual project source and establish a verified baseline before renting or transferring large files.

**Prerequisites:** Project checkout or deployment package and the three deployment documents. The current workspace lacks these; ask for their location or upload before this phase proceeds.

**Tasks:**

- [ ] Obtain exact project root and confirm it contains policy source, scripts, configs, deployment package and documents.
- [ ] Record `git rev-parse HEAD`, branch and `git status --short`; compare with `6e0b9f1`.
- [ ] Verify package/archive presence, size and SHA-256 against expected values; do not rebuild absent files silently.
- [ ] Verify checkpoint path/config and required files without modifying them.
- [ ] Inspect both Dockerfiles and image metadata; identify base CUDA runtime, Python, entrypoint, user, mounts and GPU requirements.
- [ ] Read all three deployment docs and inspect every script in the inventory table, including `--help` and destructive/overwrite behavior.
- [ ] Inspect Docker configs for network mode, simulator endpoint, ports, Xvfb/livestream flags, storage mounts, seeds and output paths. Record exact values; no port is known from the currently available materials.
- [ ] **VERIFY BEFORE EXECUTION:** document which process initiates gRPC; the actual listener bind address and port; Docker network name; service/container aliases; and startup/readiness dependencies from source/config. Do not publish gRPC publicly.
- [ ] Confirm checksum manifest contents and package builder behavior.
- [ ] Resolve differences between supplied project context, process log and source. Update this plan or the deployment checklist before execution.

**Commands — VERIFY BEFORE EXECUTION (run from repository root only after files are available):**

```bash
git rev-parse HEAD
git status --short
find . -maxdepth 3 -type f | sort
sha256sum deployment/ecm27_policy_package.tar.gz
sha256sum robofinals_ecm2027-chamber-service-1fd0e3ea9.tar.gz
```

The two `sha256sum` paths are conditional: confirm the actual archive location/name first. Do not run the second command against a missing archive or download it as part of this audit.

**Expected result:** Source tree and all named documents/scripts are located; exact commit/status, hashes, config values and script responsibilities are recorded.

**Verification and completion criteria:** Required archive hashes match; Git state is understood; no essential path/port/command remains guessed. If project files cannot be supplied, stop here.

**Possible issues / recovery:** Missing archive/documents, changed commit, dirty tree, bad hash or omitted checkpoint means pause and request the correct artifact or reconcile discrepancy with project owner. Never overwrite an unexpected existing package.

### Phase 1 — Vast.ai instance selection

**Objective:** Rent only an offer that meets the architecture and lifecycle requirements.

**Prerequisites:** Phase 0 storage/compute estimate and a current price ceiling/maximum runtime decision.

**Tasks:**

- [ ] Filter for explicit Vast VM template and Ubuntu 22.04; validate the selected offer supports VM launch, not just containerized instances.
- [ ] Review GPU, CPU/RAM, local/persistent disk, bandwidth, host reliability, price and port mapping details.
- [ ] Ask/verify whether disk persists across stop/restart and whether any volume survives destroy or migration. Do not assume persistence.
- [ ] Confirm SSH public key is configured before creating VM; Vast's published guidance says running-VM SSH key editing is not supported.
- [ ] Confirm desktop streaming can be reached privately (provider-forwarded port, VPN or SSH tunnel) and the needed range is available.
- [ ] Save offer/instance identifiers, price components and lifecycle terms before rental.
- [ ] Reject any ambiguous VM type, missing GPU passthrough, inadequate disk, inaccessible SSH or insecure desktop access.

**Commands:** None; offer verification is through the current Vast console/docs. Do not rent until offer checklist is complete.

**Expected result:** One qualifying VM offer with documented capacity, access and storage behavior.

**Verification and completion criteria:** All accept-list items checked in selected offer. VM-specific statements in the 2024 Vast announcement are background; current UI/terms control.

**Possible issues / recovery:** No suitable VM offers, changing availability/price, port limits or ambiguous data retention. Wait for a qualifying offer or revise resource assumptions from verified Phase 0 measurements; do not substitute a standard container if Docker Engine inside VM is required.

### Phase 2 — Initial access and remote development

**Objective:** Establish secure and recoverable Windows-to-VM administration.

**Prerequisites:** Phase 1 VM created and SSH key attached at launch.

**Tasks:**

- [ ] Connect from Windows PowerShell using the SSH command/forwarded endpoint shown by the instance.
- [ ] Confirm host key through an expected provider fingerprint/channel before accepting.
- [ ] Verify user, sudo capability and access to the persistent project location.
- [ ] Create a named SSH config alias and test reconnect after disconnect.
- [ ] Install VS Code locally on Windows and Microsoft Remote - SSH extension; connect to host and open project directory after transfer.
- [ ] Run Codex in the remote project environment, not in the local Windows checkout; use the existing repo branch and review diffs.
- [ ] Confirm whether stopping and restarting retains VM disk, SSH endpoint and keys. Record changed endpoints and recovery commands from provider UI.

**Commands:** Use the exact SSH command shown by Vast for the instance. Do not invent host, port or username. VS Code's Remote - SSH opens the same SSH target after the Windows SSH connection succeeds.

**Expected result:** PowerShell SSH and VS Code Remote - SSH both reach the Ubuntu VM and project files.

**Verification and completion criteria:** Remote `uname -a`, `id`, and `pwd` show the VM; VS Code status indicates SSH host; new session reconnects after terminal closure.

**Possible issues / recovery:** Wrong forwarded port/user, unregistered key, host key mismatch or instance endpoint change. Re-read the provider's current access details; do not disable host-key checks or expose private keys.

### Phase 3 — Ubuntu desktop and browser display

**Objective:** Provide optional browser access to a graphical session without destabilizing the simulator display.

**Display distinction:** Selkies/NoVNC presents a desktop tied to its configured graphical display. `xvfb-run -a` creates a separate virtual X display for the process it wraps. Running the simulator under Xvfb does **not** automatically show its windows in the Selkies/NoVNC browser desktop. Treat these as separate display paths until the simulator's supported output mechanism is confirmed.

**Prerequisites:** SSH working; selected offer provides a secure route for the desktop connection.

**Tasks:**

- [ ] Inspect existing Ubuntu desktop, display server, GPU renderer and sessions before adding packages.
- [ ] Install XFCE only if a desktop is absent and chosen streaming solution requires it.
- [ ] Evaluate Selkies or NoVNC against VM host Ubuntu, GPU toolkit, browser, authentication and port-forwarding constraints.
- [ ] **Mandatory — VERIFY BEFORE EXECUTION:** inspect the official simulator image, launch scripts and documentation for livestream/display support and determine exactly how simulator output will be viewed remotely.
- [ ] Select and document one verified viewing path: (a) official simulator livestream/client, (b) simulator GUI on the same X display served by the desktop streamer, or (c) another display mechanism supported by the simulator image. If using `xvfb-run -a`, explicitly verify how that X display connects to the viewer; do not assume the desktop streamer attaches to it.
- [ ] If Selkies is chosen, follow its current official installation docs, use a maintained pinned release, replace any sample/default credentials, and restrict access through VPN/tunnel or authenticated TLS endpoint.
- [ ] Verify desktop while SSH remains connected; perform a successful visual test that shows actual simulator output (not merely a desktop background or Xvfb startup log).
- [ ] Record display resolution and whether renderer is GPU accelerated. Avoid running a competing full desktop renderer during timed evaluations unless needed.
- [ ] Keep SSH as the primary administration and recovery method even after browser desktop access works.

**Commands:** No install command is prescribed before compatibility review. The upstream Selkies quick-start uses a container and documents port `8080`, but that does not establish this project's port forwarding or compatibility. Verify its current docs and offer before choosing it.

**Expected result:** Browser session connects securely and a screenshot/video or equivalent check proves that actual simulator output is visible through a verified supported path.

**Verification and completion criteria:** SSH remains the tested primary/recovery path; desktop auth is non-default; no unauthenticated public display endpoint exists; official livestream/shared-display/other mechanism is documented; actual simulator output passes a visual test. A desktop-only test or successful `xvfb-run` start is insufficient.

**Possible issues / recovery:** Port inaccessible, session shares GPU or display incorrectly, missing GL/EGL support, desktop consumes VRAM, Xvfb uses a different display, or livestream output is not enabled. Inspect simulator-supported display options and streamer display attachment; keep SSH and the existing headless evaluation path available while resolving. Do not alter official evaluation settings merely to make a desktop appear.

### Phase 4 — Host dependencies and NVIDIA/Docker setup

**Objective:** Confirm host GPU and install only dependencies missing from the VM image.

**Prerequisites:** SSH access; Phase 0 dependency list; backup/recovery path for host configuration.

**Tasks:**

- [ ] Inspect Ubuntu version/kernel, existing driver, Docker, toolkit, Python and disk before installing.
- [ ] Avoid full OS upgrade and avoid replacing a working driver. Confirm current driver supports RTX 5090 and the simulator image's CUDA runtime.
- [ ] Install only missing tools required by deployment scripts: Git, Git LFS if needed, curl/wget, tar/unzip, build tools, jq, tmux, htop, Python if a host-side tool requires it, Xvfb only if required by the simulator launch path.
- [ ] Install Docker Engine only if missing and verify daemon/storage location. Avoid changing data-root after image import unless needed and backed up.
- [ ] Record Docker's configured data-root, backing filesystem, capacity and free space. Compare its available capacity with a written estimate of compressed archive bytes, loaded/extracted Docker layers, checkpoint, policy image/build layers, logs, fragmented MP4 recordings, experiment outputs, caches and working headroom.
- [ ] Install NVIDIA Container Toolkit from NVIDIA's current supported Ubuntu instructions only if missing; configure Docker runtime and restart only after checking no workload is active.
- [ ] Restrict Docker access: Docker group membership can grant root-equivalent control. Use the least-privilege policy determined by the project workflow.
- [ ] Verify host GPU and a minimal GPU container before loading the 14.98 GiB archive.
- [ ] **VERIFY BEFORE EXECUTION:** inspect the host driver compatibility against the CUDA runtime actually required by both existing images and the installed NVIDIA Container Toolkit version/configuration. Do not change the project's CUDA configuration without evidence of a compatibility failure and a documented minimal fix.
- [ ] Record package, driver, Docker and toolkit versions.

**Read-only host audit commands:**

```bash
uname -a
lsb_release -a
lscpu
free -h
df -h
lsblk
nvidia-smi
docker --version
docker info
docker info --format '{{.DockerRootDir}}'
docker system df -v
python3 --version
id
```

Commands may be unavailable; record that as a finding rather than treating it as proof the dependency is absent. The project preflight may offer more authoritative checks.

**Conditional GPU container check:** First verify the host driver's compatibility with CUDA 12.8 using NVIDIA's compatibility documentation. Run the following smoke test only if compatible and if disk/network budget permits; it may download the image:

```bash
docker run --rm --gpus all nvidia/cuda:12.8.0-runtime-ubuntu22.04 nvidia-smi
```

This pulls an image if absent. If the host driver is not compatible, skip this CUDA 12.8 test and select a smoke-test image/runtime compatible with the existing host driver, or report the driver/image mismatch for review. Separately validate the actual simulator and policy images against the host driver and NVIDIA Container Toolkit. Do not change the existing project CUDA configuration merely to make the generic smoke image pass.

**Expected result:** Host `nvidia-smi` identifies RTX 5090; `docker info` succeeds; test container sees GPU.

**Verification and completion criteria:** Host driver and Toolkit are compatible with the actual images; project preflight succeeds; a GPU smoke check compatible with the host passes; no unresolved Docker storage exhaustion issue. CUDA 12.8 is not a mandatory test when host-driver compatibility is not established.

**Possible issues / recovery:** GPU absent, incompatible driver/kernel, Docker permission/daemon failures, missing port/network access or test image unavailable. Inspect driver/runtime logs; defer driver replacement until a documented compatibility issue and maintenance/recovery plan exist.

#### Storage accounting gate

Before transfer, image load/build, evaluation and export, measure actual sizes rather than assuming 250–300 GB is enough:

- [ ] Policy and simulator archive sizes (compressed), using filesystem metadata.
- [ ] Docker image/layer sizes after load and build, from Docker's view and the Docker data-root filesystem.
- [ ] Checkpoint and extracted project files.
- [ ] Expected score/event/telemetry logs, MP4 fragments and per-seed experiment outputs.
- [ ] Temporary extraction/build space, Docker writable layers, OS/cache use and a safety margin.
- [ ] Capacity and free bytes of each intended destination before each write.
- [ ] Which exact data lives on VM root disk, attached volume, Docker data-root, and external backup.

**VERIFY IN SELECTED OFFER:** test/document what survives VM stop, restart, destroy and migration. A persistent-looking mount is not accepted as persistent until its provider lifecycle semantics are confirmed. Keep original archives and results until checksummed backup is verified; do not prune to recover space without explicit authorization.

### Phase 5 — Transfer and verify project assets

**Objective:** Place verified source/package assets on persistent storage without replacing existing data.

**Prerequisites:** Phase 0 artifacts available locally; Phase 1 storage meets measured capacity; secure transfer path.

**Tasks:**

- [ ] Transfer the policy package and simulator archive from known sources using approved SSH/SCP/rsync or source URLs verified by the repository docs.
- [ ] Check free disk before transfer and again before extraction/image load. Account for archive plus unpacked Docker layers and retained backup copies.
- [ ] Confirm Docker data-root is on the intended disk and re-run the storage estimate using measured archive, extracted image/layers, checkpoint, logs, MP4 and experiment outputs. Treat 250–300 GB as a recommendation only; stop if measured peak use plus headroom exceeds available bytes.
- [ ] Verify SHA-256 before extraction/load. Preserve archive originals.
- [ ] Create a new versioned directory such as `~/ecm2027/deploy-6e0b9f1`; do not overwrite an existing project directory.
- [ ] Extract policy package to the new directory only after its hash matches. Verify its internal manifest and checkpoint/config presence.
- [ ] Keep large Docker storage on the disk with sufficient capacity; inspect configured Docker data-root.
- [ ] Verify data retention for the exact project path and Docker data-root on stop, restart, destroy and migration against the selected offer; keep a separate backup for destroy-proof retention.
- [ ] Do not transfer the full demonstration dataset unless verified deployment needs it.

**Commands (only after filenames/paths are confirmed):**

```bash
sha256sum deployment/ecm27_policy_package.tar.gz
sha256sum robofinals_ecm2027-chamber-service-1fd0e3ea9.tar.gz
sha256sum -c deployment/MANIFEST.sha256
```

Expected hashes are in Section 2. Confirm whether `MANIFEST.sha256` uses relative paths and run from its intended directory. Do not use extraction commands until hash and destination are confirmed.

**Expected result:** Verified package and simulator archive on persistent disk; archive remains intact; project files and checkpoint are complete.

**Verification and completion criteria:** Hashes exactly match, manifest passes, archive sizes plausible, destination and Docker storage have adequate headroom.

**Possible issues / recovery:** Interrupted transfer, hash mismatch, LFS/pointer or missing checkpoint, insufficient volume. Retry transfer to a `.partial` name, verify source, and do not overwrite the last good archive.

### Phase 6 — Docker image setup

**Objective:** Load/build exact simulator and policy images without changing working configurations.

**Prerequisites:** Verified archives, Docker GPU test passes, disk headroom confirmed, actual guides/scripts inspected.

**Tasks:**

- [ ] Inspect simulator archive metadata and image tags, then load according to guide/script.
- [ ] Confirm image `robofinals:ecm2027-chamber-service-1fd0e3ea9` exists and inspect its runtime, entrypoint, user, environment and disk usage.
- [ ] Build/load policy image exactly as documented; preserve tag expected by scripts (process log reports `ecm27-chamber-policy:latest`; verify).
- [ ] Inspect both images for Python/CUDA/runtime consistency; policy image should provide required inference runtime rather than installing a competing host CUDA stack.
- [ ] **VERIFY BEFORE EXECUTION:** test the actual simulator and policy images against the host driver and NVIDIA Container Toolkit, including CUDA compatibility, architecture and GPU visibility. Do not change the project's CUDA configuration without evidence that a specific compatibility failure requires it.
- [ ] Verify Docker network and connection direction from the official gRPC code/config; record exact port and address from source.
- [ ] Record the actual gRPC initiator/listener, bind address, port, Docker network, service aliases and startup/readiness ordering from source/config. Do not guess values or expose gRPC publicly.
- [ ] Test policy image GPU visibility and checkpoint load without starting full evaluation, if the script provides a smoke test.
- [ ] Confirm simulator display requirements; process log reports `xvfb-run -a` because server is non-headless without livestream, but verify script and image.
- [ ] Do not prune images/volumes or overwrite tags used by prior results.

**Commands:** Use only repository-documented image load/build commands found in Phase 0. Do not invent `docker load`, `docker run`, network or port flags if scripts already encode them; inspect before execution.

**Expected result:** Both exact images visible via `docker image ls`; image configuration and networking are understood; policy smoke check succeeds.

**Verification and completion criteria:** Image tags/digests recorded, GPU available where required, endpoint reachable on private Docker network, display path confirmed.

**Possible issues / recovery:** Load failure, disk full, wrong architecture, CUDA mismatch, image tag drift, X display or gRPC connectivity. Retain archives and images; fix the documented cause, not by ad hoc Dockerfile edits.

### Phase 7 — Cloud preflight and bootstrap

**Objective:** Let existing automation validate prerequisites and prepare deployment, after human review.

**Prerequisites:** Phases 0–6 complete; scripts inspected; no conflicting containers/jobs; output directory and logs on persistent storage.

**Tasks:**

- [ ] Read `ecm27_cloud.sh`, `cloud_preflight.sh` and `cloud_bootstrap.sh` line by line; identify downloads, writes, restarts, port exposure and overwrite behavior.
- [ ] Start `tmux` session and capture stdout/stderr to a timestamped persistent log, taking care that secrets are not echoed.
- [ ] Run preflight first; do not run bootstrap if any blocking check fails.
- [ ] Resolve only observed blockers, one at a time; avoid OS/driver changes unless justified.
- [ ] Review bootstrap effects and confirm it will not overwrite baseline/results; then run only if its behavior matches the guide.
- [ ] Verify simulator image, policy image, checkpoint loading, CUDA smoke, gRPC and output directories from logs/artifacts.
- [ ] Record current Git commit, configs, image IDs and run directory.
- [ ] Record current Git commit, checkpoint hash(es), policy configuration, simulator image digest, seed and run directory for every evaluation bootstrap performs.

**Commands reported by the process log (verify exact script help/contents first):**

```bash
bash scripts/ecm27_cloud.sh preflight
bash scripts/ecm27_cloud.sh bootstrap
```

The historical log reports bootstrap downloads/loads the simulator image, builds the policy image, runs a CUDA check and a first V0 seed 42 evaluation with score extraction. This is **not freshly verified**. Bootstrap may be expensive and downloads roughly 14.98 GiB if the archive/image is unavailable. Inspect its implementation and confirm the current guide before running. If the inspected script does run an evaluation, determine whether it completes the full official seed-42 V0 episode and produces the required provenance/artifacts; a smoke check or partial run does not count as that evaluation.

**Expected result:** Preflight passes; bootstrap completes the documented image setup and any verified initial evaluation with logs and artifacts.

**Verification and completion criteria:** All blocking preflight checks pass; image IDs and checkpoint are verified; no hidden mock environment is used for claimed official results; process exits successfully and report artifacts are present.

**Possible issues / recovery:** Hugging Face/network/auth, low disk, Xvfb display, Docker GPU, image tag, config path or gRPC. Preserve logs and partial outputs; inspect before retry because bootstrap may resume or overwrite.

### Mandatory per-run dual-backup gate (bootstrap, Phases 8–10, retries and failures)

Every simulation/evaluation attempt gets its own backup record, including bootstrap evaluations, successful runs, failed runs, interrupted runs and retries. A run is not considered safely complete until its code and run artifacts are verified in both GitHub and Google Drive.

- [ ] Before launch, commit and push the exact source and run configuration to GitHub. If the tree is dirty, review and commit the intended changes first; record the resulting commit SHA. Never put credentials, tokens, private keys or `.env` files in the commit.
- [ ] Create a unique, non-reused run ID (UTC timestamp + policy/variant + seed) and persistent `runs/<run_id>/` directory. Do not overwrite a prior attempt.
- [ ] Write a run manifest containing run ID, Git commit, checkpoint SHA-256, policy/config SHA-256, simulator image digest, seed, start/end time and final status. Record all output paths and a `SHA256SUMS` inventory.
- [ ] Before launching, estimate the run's output and verify Google Drive quota, GitHub LFS per-file limits, remaining storage/bandwidth and any billing limits. **VERIFY BEFORE EXECUTION:** the connected GitHub account's actual LFS plan/usage and the authorized Drive account, destination folder and remaining capacity. If either destination cannot hold the required copy, do not start a paid run.
- [ ] After every attempt, package the exact source snapshot/commit, run configuration, manifest, checkpoint(s) when applicable, simulator outputs, score/metrics/events, logs and MP4 fragments. Keep a complete run bundle in a unique Google Drive folder and in GitHub under `runs/<run_id>/`; track large binary outputs with Git LFS, not ordinary Git blobs.
- [ ] Use a protected rclone Google Drive remote and `rclone copy` to the unique run folder; never use a deletion-capable sync for backup. Keep OAuth/config secrets outside the repository and restrict Drive sharing to the intended account/team.
- [ ] Verify the full Drive inventory and hashes against `SHA256SUMS`. Verify GitHub commits the actual Git LFS objects, not only pointer files, and that the source commit and manifest are present. Record both destination URLs/commit and verification status in the run index.
- [ ] If either upload or verification fails, retain all server-side originals and logs, mark the run backup incomplete, and retry without overwriting or deleting the only copy. Do not stop/destroy the VM or prune source artifacts until both destinations pass verification.

**Storage constraint:** GitHub LFS has account-level file-size, storage and bandwidth limits that depend on the current plan and usage. Check these before each run; a Git LFS pointer alone is not a backup of its payload. If a run cannot fit both verified destinations, pause and resolve storage/budget before running rather than silently claiming a dual backup.

### Phase 8 — First official evaluation: V0, seed 42

**Objective:** Establish the baseline with the official simulator before trying any candidate policy.

**Prerequisites:** Bootstrap/preflight success, seed/config inspected, enough persistent disk for recordings, V0 immutable.

**Tasks:**

- [ ] Confirm evaluator config selects `v0_baseline` and seed 42; if script already performs this, verify run manifest.
- [ ] Confirm simulator and policy containers both start and connect through the configured official gRPC path.
- [ ] If bootstrap completed a full official V0 seed-42 evaluation and its results pass the Phase 8 provenance/artifact checks, reuse that result and do not repeat it. If bootstrap did not perform the complete official evaluation, run V0 seed 42 once here. Avoid duplicate runs.
- [ ] Record checkpoint hash(es), exact policy configuration, simulator image digest, Git commit and seed for this evaluation in its manifest/report or adjacent immutable run record.
- [ ] Verify the complete six-stage task including sponge return and all official 13 scoring points; do not infer stage success from robot motion alone.
- [ ] Inspect `score.json`, `manifest.json`, `events.jsonl`, `chamber_service_metrics.json`, MP4 fragments, console logs and `FAILURE_ANALYSIS.md` where generated.
- [ ] Record official score/13, each score component/stage, complete/crash/timeout status, runtime, throughput, inference latency, RPC errors and failures.
- [ ] Create `FIRST_CLOUD_EVALUATION_REPORT.md` from actual artifacts. Do not claim complete if the process crashes or only partial data exists.

**Commands:** Prefer the verified wrapper documented by source. The historical process log says `bootstrap` runs V0 seed 42; inspect whether it is a complete official evaluation and reuse its verified result when it is. Only execute a Phase 8 evaluation if bootstrap did not produce one. Any standalone command must come from inspected script help/config, not be guessed.

**Expected result:** Exactly one attributable official-simulator V0/seed 42 result, from bootstrap or Phase 8, with manifest, score, events, metrics and videos where enabled.

**Verification and completion criteria:** Run provenance proves official simulator image digest, checkpoint hash(es), Git commit, V0 config and seed 42; all requested artifacts are checked; report differentiates missing artifact from zero score. No redundant second V0 run is performed.

**Possible issues / recovery:** Incomplete video, no score, policy timeout, RPC failure, simulator crash or no stage progression. Preserve the run and diagnose from logs/video/events before retrying.

### Phase 9 — Controlled policy comparison

**Objective:** Compare candidates only after baseline review.

**Prerequisites:** Phase 8 report reviewed, comparison matrix and behavior confirmed from `run_experiments.sh`/config.

**Tasks:**

- [ ] Keep V0 baseline files unchanged.
- [ ] Define and record a policy-comparison seed set from the inspected config. It must be disjoint from held-out validation seeds.
- [ ] Run V0, V1, V2 and V5 through existing experiment automation using identical comparison seeds and simulator conditions.
- [ ] If the Phase 8 V0 seed-42 run is an exact match for a V0 comparison condition (same checkpoint hash, policy config, simulator digest, Git commit and configuration), reuse its result instead of repeating that episode; otherwise retain the distinct run with its own provenance.
- [ ] Inspect actual seed matrix; process log historically reports `[42, 101, 202]` and an order including V0, V5, V2/V1 variants. Confirm current requested variants rather than assuming, and reserve separate held-out seeds before comparison.
- [ ] For every run, record checkpoint hash(es), policy configuration, simulator image digest, Git commit and seed.
- [ ] Keep hybrid FSM primitives disabled unless separately authorized/tested.
- [ ] Compare official score, task completion, per-stage outcomes, failures, latency, throughput and RPC health. Offline RMSE is supporting evidence only.
- [ ] Preserve each run's manifest/config/seed and ensure no output path collision.
- [ ] Write a comparison summary and freeze the selected candidate using comparison-seed results only. Do not use held-out outcomes for policy selection, and do not label V5 best based only on offline metrics.

**Commands reported by process log (verify script before execution):**

```bash
bash scripts/ecm27_cloud.sh experiments
```

**Expected result:** Comparable per-seed official outcomes for configured variants, with V0 preserved.

**Verification and completion criteria:** Same comparison seeds/configuration, comparison and held-out sets are disjoint, no missing runs hidden in averages, all runs official, provenance fields are present for every run, script/artifact paths recorded, and candidate selection is documented before held-out evaluation.

**Possible issues / recovery:** OOM, throughput changes, seed mismatch, stale checkpoint/config, overwritten output. Stop experiment batch safely; preserve completed results and correct config/path before resuming.

### Phase 10 — Multi-seed validation

**Objective:** Measure consistency of the leading candidate on seeds not used to select it.

**Prerequisites:** Phase 9 candidate selection documented; held-out seed config inspected and results destination unique.

**Tasks:**

- [ ] After candidate selection is frozen, run the selected policy on held-out validation seeds using the same simulator/policy image and environment settings.
- [ ] Keep results separate from comparison seeds and preserve per-run records.
- [ ] Record checkpoint hash(es), selected policy configuration, simulator image digest, Git commit and seed for every held-out run.
- [ ] Do not use held-out scores, videos or failure analysis to choose/tune the policy being reported as selected. If they inform a later change, treat that as a new comparison and reserve a new untouched held-out set.
- [ ] Calculate mean official score, standard deviation, full completion rate and per-stage success; include sample size.
- [ ] Inspect inconsistent stages, failures, latency and simulator throughput.
- [ ] State limitations; one successful run is not evidence of robust performance.

**Commands:** Use existing held-out config/runner only after reading it. No seed values or command flags are specified here because current repository files are unavailable.

**Expected result:** Reproducible multi-seed validation table and failure summary.

**Verification and completion criteria:** Every reported run maps to a seed, checkpoint hash(es), policy config, Git commit and simulator image digest; comparison and held-out seeds are disjoint; candidate choice predates access to held-out outcomes; statistics recompute from raw score files.

**Possible issues / recovery:** Held-out config missing, accidental seed overlap or result collision. Pause and correct metadata before any rerun; never rewrite original outcomes.

### Phase 11 — Results export and backup

**Objective:** Make results portable and verified before stopping or destroying the VM.

**Prerequisites:** All evaluations complete; export script and destination behavior inspected; persistent external backup destination available.

**Tasks:**

- [ ] Export scores, manifests, event logs, metrics, videos, configs, experiment metadata and relevant console logs using the existing script.
- [ ] Confirm every attempted run has its own completed per-run dual-backup record in both GitHub and Google Drive, including failed/interrupted attempts.
- [ ] Verify archive contents, checksums and ability to list/open the exported archive.
- [ ] Restore/list a representative run bundle from each destination and confirm its files and checksums; copy final export and required metadata to storage that survives VM destruction.
- [ ] Record final project commit, Docker tags/digests, driver/runtime versions, configs, seeds and reproduction steps.
- [ ] Only after backup verification, decide whether to stop, preserve or destroy instance according to Vast lifecycle semantics. Never destroy before confirming which storage survives.

**Command reported in process log (verify export script):**

```bash
bash scripts/ecm27_cloud.sh export-results
```

**Expected result:** Complete results package is present on persistent/external storage and independently verified.

**Verification and completion criteria:** Export contents checked, checksums match, a restore/list operation succeeds, and storage lifecycle is understood.

**Possible issues / recovery:** Missing video/logs, export path ephemeral, quota/transfer failure. Keep VM/disk intact, fix destination or rerun non-destructive export; do not destroy instance.

## 6. Time and cost allocation

Estimates assume project artifacts are supplied and no driver/host issue blocks progress. They are planning ranges, not guarantees. The transfer/image path and debugging can add hours. No fixed total cost is quoted because Vast.ai offer, storage, bandwidth and availability are dynamic.

| Work | GPU rental needed? | Planning time | Notes |
|---|---:|---:|---|
| Phase 0 source/package audit and checksum verification | No | 1–3 h | Longer if project package/docs are incomplete |
| Offer research and VM checks | No | 0.5–2 h | Availability/prices fluctuate; do this before starting paid runtime |
| VM creation, SSH and remote IDE | Yes | 0.5–2 h | VM boot can be slower than container rental |
| Desktop/streaming setup | Yes | 1–3 h | Optional and potentially more if ports/graphics need tuning |
| Host driver/Docker/toolkit and smoke checks | Yes | 1–3 h | More if image needs driver/kernel recovery |
| Transfer and checksum of policy + simulator assets | Usually yes, if only instance storage available | 0.5–4+ h | 14.98 GiB transfer is bandwidth-dependent; preserve time to hash/load |
| Docker image load/build and runtime validation | Yes | 1–3 h | Reported image footprint ~52.7 GB; storage and I/O affect time |
| Preflight/bootstrap/first launch | Yes | 1–4+ h | Network, cold caches, first Kit startup and debugging can extend this |
| V0 seed 42 evaluation and review | Yes | 1–3+ h | Depends on episode/simulator throughput and output encoding |
| Variant comparison and held-out evaluation | Yes | 2–8+ h | Number of seeds/variants and failures drive duration; reserve budget |
| Export and backup | Maybe | 0.5–2 h | Can be done after stopping GPU only if persistent storage remains available |

### Reduce paid GPU time

- Complete source audit, checksum, archive manifest check and offer/lifecycle review before rental.
- Upload/archive large files to verified persistent storage before GPU rental if supported and cheaper; test endpoint/bandwidth before committing.
- Use a short initial VM session for access, driver, Docker and preflight; stop only after confirming what survives stop.
- Run V0 once before experiment matrix. Do not rerun already completed cloud-specific validation without a failure reason.
- Keep only necessary output videos/resolution per existing config; do not alter official evaluation settings without approval/rules.
- Schedule experiment batches and set an explicit spend/time ceiling based on live price. Avoid idle GPU while analyzing logs; ensure data survives before stopping.
- Do not count stopping as destroying. Verify billing and storage behavior in current Vast UI/docs.

## 7. Progress and reproducibility records

After each completed phase update `CLOUD_DEPLOYMENT_PROGRESS.md` with date/time, completed/pending items, commands and versions, stdout/stderr log path, test/evaluation result, errors/fixes, Git commit, image tags/digests, artifact path and next action. Redact all API/Hugging Face credentials, SSH secrets and tokens. Keep configs and per-seed manifests with results. Do not create the progress file as evidence of a phase that has not happened.

## 8. Troubleshooting guide

| Symptom | First checks | Safe response |
|---|---|---|
| SSH unavailable after restart | Instance state, current endpoint/forwarded port, attached key, offer lifecycle | Refresh endpoint from provider; preserve host-key checking; do not re-rent/destroy until storage state is known |
| VM template missing or offer is container-only | Template selection and VM marker in current offer | Reject offer if Docker-in-VM is a requirement; do not attempt DinD in ordinary container |
| `nvidia-smi` fails on host | PCI/GPU visibility, driver/module, VM passthrough | Stop deployment; diagnose supported driver/provider path before Toolkit or Docker changes |
| Docker GPU test fails | Host `nvidia-smi`, toolkit version/runtime config, Docker daemon | Follow NVIDIA Toolkit troubleshooting; avoid reinstalling host driver without evidence |
| Disk usage unexpectedly high | `df -h`, Docker data-root, archive and image sizes | Stop downloads/imports; expand/select appropriate storage before further writes; never prune unapproved images/volumes |
| Simulator exits at display startup | Launch script, Xvfb/livestream settings, container logs | Confirm `xvfb-run -a` requirement from current guide; preserve official config |
| Policy fails to connect | Actual gRPC bind address, Docker network, startup order, logs | Inspect official interface/config; do not guess or publish a new port |
| Score missing or run incomplete | manifest/events/metrics/console logs and evaluator exit status | Mark run incomplete; use analysis/video before rerunning; never report a score as official without provenance |
| No stage progress / wrong motion | observation/action logs, transforms, seed, checkpoint/preprocessing config, video | Diagnose one hypothesis at a time; retain 20D action and official adaptation; compare against V0 |
| Stream/desktop consumes GPU resources | `nvidia-smi`, display process, desktop session | Close or pause optional desktop during evaluation, then re-run only if needed and record conditions |

## 9. Final acceptance checklist

- [ ] Correct source commit/package, checkpoint and manifests verified before deployment.
- [ ] Actual selected instance is a Vast VM, not ordinary container; lifecycle and charges understood.
- [ ] Ubuntu, RTX 5090, driver, RAM, CPU, disk and network measured and recorded.
- [ ] SSH from Windows and VS Code Remote - SSH work; Codex runs against remote project.
- [ ] Browser desktop is secure and authenticated; SSH remains the tested primary/recovery method.
- [ ] Actual simulator output passed a visual test through a simulator-supported display path; Xvfb and browser desktop display are not assumed to be shared.
- [ ] Docker Engine and NVIDIA Container Toolkit are verified; minimal GPU container sees the RTX 5090.
- [ ] Docker data-root and measured peak storage needs (archives, layers, checkpoint, logs, MP4s and experiments) fit with headroom; persistence behavior is verified for stop/restart/destroy.
- [ ] Maximum hourly cost, maximum total budget and maximum paid runtime were set before rental; actual charges stay within limits.
- [ ] CUDA 12.8 smoke test ran only if host-driver compatible; actual simulator/policy images were checked against driver and Toolkit without unnecessary CUDA changes.
- [ ] Simulator and policy images are separate, correct and connected over verified private gRPC network/config.
- [ ] gRPC initiator, listener, bind address, port, Docker network and startup dependencies are recorded from source; no gRPC port is public.
- [ ] Official simulator Xvfb/display requirement is verified from checked-in implementation.
- [ ] Preflight/bootstrap pass and leave auditable logs; no guessed ports/flags or destructive cleanup.
- [ ] V0 seed 42 completed in official simulator, with score/13 and complete stage/artifact report.
- [ ] V0/V1/V2/V5 comparison uses matched comparison seeds, disjoint from held-out validation seeds.
- [ ] Candidate selection is frozen using comparison results before held-out results are viewed.
- [ ] Every evaluation records checkpoint hash(es), policy config, simulator image digest, Git commit and seed.
- [ ] Held-out multi-seed statistics and failure analysis are recorded without using held-out results to select the reported policy.
- [ ] 20D ACT output, nine-field observation restriction, transforms, preprocessing override, CPU PhysX/GPU cameras, sponge return and 13-point official task rules remain intact.
- [ ] Export and backup are checksummed and verified before VM destruction.
- [ ] Every run has code/config and simulation artifacts backed up and verified in GitHub (LFS for large binaries) and Google Drive; no unverified run is marked complete.
- [ ] Competition readiness is not claimed unless evaluation evidence supports it.

## 10. Official references

- [Vast.ai VM rental announcement and VM-specific behavior](https://vast.ai/article/announcing-virtual-machine-rental-on-vast-ai)
- [Vast.ai documentation](https://docs.vast.ai/)
- [Vast.ai console](https://cloud.vast.ai/)
- [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/)
- [Official ECM simulator repository](https://github.com/rocochallenge/ecm2027_sim_track)
- [Pretrained ACT checkpoint](https://huggingface.co/sgeaichallenge/ecm27_sim_track)
- [ECM demonstration dataset](https://huggingface.co/datasets/rocochallenge2025/ecm2027_sim_data)
- [Docker Engine installation on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit installation guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [VS Code Remote - SSH](https://code.visualstudio.com/docs/remote/ssh)
- [Selkies documentation](https://docs.selkies.io/latest/)
- [OpenAI Codex CLI](https://developers.openai.com/codex/cli/)
- [GitHub large-file and Git LFS guidance](https://docs.github.com/en/repositories/working-with-files/managing-large-files)
- [Git LFS storage and bandwidth billing](https://docs.github.com/en/billing/concepts/product-billing/git-lfs)
- [rclone Google Drive backend](https://rclone.org/drive/)
- [rclone verification with `check`](https://rclone.org/commands/rclone_check/)

