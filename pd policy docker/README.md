# ECM 2027 autonomous ACT policy

The policy uses the ECM 2027 organizers' checkpoint 40000 with Action Chunking Transformer inference. At each inference it receives the head and wrist RGB streams and the Galbot joint positions. It predicts arm, gripper, and base actions. The client translates the checkpoint's four legacy wheel channels into the evaluator's 19-value interface with three base velocity commands. Every environment has independent action ensembling and reset handling.

The container packages the weights, preprocessor, postprocessor, and runtime dependencies. It reads `ECM27_EVAL_ENDPOINT` and uses the host's gRPC interface. No recorded trajectory, simulator object poses, downloads, or hosted inference service are used during evaluation.

## Build and run

Fetch and verify the pinned checkpoint using Python 3.12, then build the image from this directory. The large model files and Docker archive stay outside Git. The build copies the verified model into the image so inference can run offline.

```bash
python3.12 fetch_model.py
docker build --platform linux/amd64 -t ecm-dev3-chamber-act:1 .
```

On an NVIDIA Docker host with a local evaluator listening on port 51674:

```bash
docker run --rm --gpus all --network host \
  -e ECM27_EVAL_ENDPOINT=127.0.0.1:51674 \
  ecm-dev3-chamber-act:1
```

The Python process remains available for successive episodes. Add `--max-steps 4200` for a bounded local test. Check the image can load and infer offline without an evaluator:

```bash
docker run --rm --gpus all --network none ecm-dev3-chamber-act:1 --smoke
```

## Model and evaluator

Weights and preprocessing are provided by the [ECM 2027 organizers](https://huggingface.co/sgeaichallenge/ecm27_sim_track). File hashes and pinned download URLs are in [model-sources.json](model-sources.json). Build and evaluation follow the [host simulator repository](https://github.com/rocochallenge/ecm2027_sim_track) and [host FAQ](https://docs.google.com/document/d/1BhqCn5QO8kWDkaibk2TsQPP3jNJ4uTyVRjx2UktMkZA/edit). The model is a baseline. Its ability to complete individual stages must be measured in the evaluator.

## Local validation

The image passed CUDA inference with Docker networking disabled. PyTorch needs a writable temporary directory when the container uses a read-only root filesystem. In that case, add `--tmpfs /tmp:rw,mode=1777,size=256m`.

In a two-environment Isaac Sim run with randomized starting poses, the policy sent distinct 19-value actions to both environments. I stopped the run after 1,528 steps because neither robot had stabilized the open lid. The scores were 0/13 and 1/13. The second robot received the initial lid-lift point. See [local metrics](verification/local-metrics.json). This baseline has not demonstrated all six stages or reliable performance across starting conditions. The earlier vision controller remains the better-scoring Docker baseline in our local tests.

A separate seed-43 test ran the actual Docker image with networking disabled and a read-only root filesystem. A Unix socket connected the container to the local evaluator. The evaluator accepted all 1,200 commands and awarded 0/13. See the [container metrics](verification/container-metrics.json) and [container log](verification/container-policy.log).
