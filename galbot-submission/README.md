# Galbot full-service integration

This branch imports the scored Stage 1–4 source snapshot and keeps the frozen Stage 5–6 controllers. The full runner uses one Isaac Sim episode and obtains prerequisite points through the opening, extraction and packing policy. Stage 4 hands off only after its controller completes and the first ten evaluator points are set. Stage 5 receives the live robot observation.

The Stage 4 source trace stopped at tick 14,156 while holding the sponge. The force monitor identified left arm link 5 against the chamber at 252.54 N. The return now uses the existing checked retreat, lateral transit and docking planner before sponge placement.

Stage 6 retains the local hinge and substep force adapter, experimental wrist servo and phase-specific fingertip allowance from the recorded diagnostic. The cap for total lid contact is 142 N. Unintended fixture contact is still monitored at 30 N. The verified diagnostic used simulator observations and wrist gain changes. Competition-policy compatibility and a complete six-stage score require separate verification.

## Local launch

```bash
export GALBOT_RUNTIME='/home/dev3/ECM-NVIDIA-ISSAC/ECM Setup Procedure'
export GALBOT_SHADER_CACHE='/root/SINGAPORE_CHALLENGE/.ecm-local/seed1-stage456-master-brief.IXUxuf/cache'
./run_full_service.sh "$(mktemp -d "$PWD/.ecm-local/full-seed1.XXXXXX")"
```

The runner uses 19-value actions with robot-root wrist poses and body-frame base velocities. The control interval is 20 ms, with 5 ms contact samples in the guarded closer. The local recorder saves the head and both wrist streams. Stage 5, Stage 6 and their shared motion and geometry modules matched the frozen source file contents.

## Evaluator policy container

Build the policy image from the integration repository root.

```bash
docker build --platform linux/amd64 -t galbot-policy:local .
```

The default entrypoint connects to `ECM27_EVAL_ENDPOINT`, supplied as `host:port` by the evaluator. It maintains independent policy state for each environment and resets the corresponding state when the evaluator ends that episode. The policy runs on CPU and requires no GPU or external model weights. Isaac Sim and the scene assets run on the evaluator side.

For a local gRPC evaluator listening at `127.0.0.1:50000` on Linux, run the image with host networking. To deliver an image archive, use `docker save`.

```bash
docker run --rm --network host -e ECM27_EVAL_ENDPOINT=127.0.0.1:50000 galbot-policy:local
docker save -o galbot-policy.tar galbot-policy:local
```

The container uses the public RGB and proprioception fields for all six stages. Stage 6 uses the existing RGB-driven `LeftPushCloser`. The higher-load local diagnostic depends on simulator hinge and force feedback and modified wrist gains. Its closure result does not establish a score for this container. The image passed a two-environment gRPC smoke test with per-environment reset. A full scored evaluator run remains unverified.
