"""Run the organizer's ECM ACT checkpoint as a local gRPC policy client."""

import argparse
import os
from pathlib import Path
import time

import cv2
import grpc
import numpy as np
import torch
from lerobot.policies.act.modeling_act import ACTPolicy, ACTTemporalEnsembler
from lerobot.policies.factory import make_pre_post_processors

from examples.policy_docker.example_policy import FIELD_SHAPES, decode
from robofinals.distributed import policy_v1_pb2 as pb
from robofinals.distributed.grpc_policy import PolicyClient


CONTROL_HZ = 50
ACT_INPUT_SIZE = (224, 224)
CAMERAS = ("first_person_camera_rgb", "left_hand_camera_rgb", "right_hand_camera_rgb")
OBSERVATION_LIMIT = 64 * 1024 * 1024


def make_batch(observations):
    batch = {"observation.state": torch.from_numpy(np.stack([obs["joint_pos"] for obs in observations]))}
    for name in CAMERAS:
        images = np.stack([
            cv2.resize(obs[name], ACT_INPUT_SIZE, interpolation=cv2.INTER_AREA)
            if obs[name].shape[:2] != ACT_INPUT_SIZE else obs[name]
            for obs in observations
        ])
        batch[f"observation.images.{name}"] = torch.from_numpy(images).permute(0, 3, 1, 2).float().div_(255)
    return batch


class ChamberACT:
    def __init__(self, checkpoint, device, frequency, count):
        os.environ["HF_HUB_OFFLINE"] = "1"
        self.policy = ACTPolicy.from_pretrained(checkpoint, local_files_only=True, strict=True).to(device).eval()
        config = self.policy.config
        if config.temporal_ensemble_coeff is None or config.output_features["action"].shape != (20,):
            raise ValueError("Expected the ECM ACT checkpoint with temporal ensembling and 20 actions")
        config.device = device
        self.preprocess, self.postprocess = make_pre_post_processors(
            config,
            pretrained_path=str(checkpoint),
            preprocessor_overrides={"device_processor": {"device": device}},
        )
        self.ensemblers = [
            ACTTemporalEnsembler(config.temporal_ensemble_coeff, config.chunk_size)
            for _ in range(count)
        ]
        self.frequency = frequency
        self.age = np.zeros(count, dtype=np.int64)
        self.actions = np.zeros((count, 20), dtype=np.float32)
        self.inferences = 0

    def reset(self, index):
        self.age[index] = 0
        self.ensemblers[index].reset()

    @torch.inference_mode()
    def act(self, observations):
        if len(observations) != len(self.age):
            raise ValueError("Evaluator changed the observation batch size during a session")
        due = np.flatnonzero(
            (self.age == 0)
            | (self.age * self.frequency // CONTROL_HZ != (self.age - 1) * self.frequency // CONTROL_HZ)
        )
        if due.size:
            batch = self.preprocess(make_batch([observations[index] for index in due]))
            chunks = self.policy.predict_action_chunk(batch)
            rows = torch.cat([
                self.ensemblers[index].update(chunks[slot:slot + 1]) for slot, index in enumerate(due)
            ])
            actions = self.postprocess(rows).float().cpu().numpy()
            if actions.shape != (len(due), 20) or not np.isfinite(actions).all():
                raise ValueError("Checkpoint must return one finite 20-element action per observation")
            self.actions[due] = actions
            self.inferences += len(due)
        self.age += 1
        return self.actions.copy()


def run_live(args):
    endpoint = os.environ["ECM27_EVAL_ENDPOINT"]
    with grpc.insecure_channel(endpoint, options=[("grpc.max_receive_message_length", OBSERVATION_LIMIT)]) as channel:
        grpc.channel_ready_future(channel).result(timeout=args.ready_timeout)
        client = PolicyClient(channel)
        transition = client.get_observation(pb.Empty(), timeout=30)
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, len(transition.observations))
        print(f"ACT connected to {endpoint} for {len(transition.observations)} environment(s)", flush=True)
        start = time.monotonic()
        for step in range(1, args.max_steps + 1):
            for index, (terminated, truncated) in enumerate(zip(transition.terminated, transition.truncated)):
                if terminated or truncated:
                    policy.reset(index)
            actions = policy.act([decode(obs) for obs in transition.observations])
            request = pb.ActionBatch(actions=[pb.Action(values=row) for row in actions])
            transition = client.step(request, timeout=30)
            if step == 1 or step % 100 == 0 or step == args.max_steps:
                print(f"Accepted {step}/{args.max_steps} steps; {policy.inferences} ACT queries; "
                      f"{step / (time.monotonic() - start):.1f} steps/s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True, help="Local pretrained_model directory")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--max-steps", type=int, default=1200)
    parser.add_argument("--ready-timeout", type=int, default=150)
    parser.add_argument("--policy-hz", type=int, default=30)
    parser.add_argument("--smoke", action="store_true", help="Check offline inference without starting a simulator")
    args = parser.parse_args()
    if not args.checkpoint.is_dir() or not (args.checkpoint / "model.safetensors").is_file():
        parser.error("--checkpoint must be a local directory containing model.safetensors")
    if args.max_steps < 1 or args.ready_timeout < 1 or not 1 <= args.policy_hz <= CONTROL_HZ:
        parser.error("step count and timeout must be positive; policy frequency must be 1–50 Hz")
    if args.smoke:
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, 2)
        image = {name: np.full(FIELD_SHAPES[name][1], 128, dtype=np.uint8) for name in CAMERAS}
        obs = {**image, "joint_pos": np.zeros(77, dtype=np.float32)}
        expected = policy.act([obs, obs])
        policy.reset(1)
        after_reset = policy.act([obs, obs])
        np.testing.assert_array_equal(after_reset[0], expected[0])
        # A reset slot is inferred as a smaller GPU batch, changing rounding slightly.
        np.testing.assert_allclose(after_reset[1], expected[1], rtol=0.005, atol=0.001)
        print(f"Offline ACT smoke passed on {args.device}; action shape {expected.shape}.", flush=True)
    else:
        run_live(args)


if __name__ == "__main__":
    main()
