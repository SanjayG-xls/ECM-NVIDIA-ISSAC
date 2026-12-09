"""Run the organizer's ECM ACT checkpoint as a local gRPC policy client."""

import argparse
import hashlib
import os
from pathlib import Path
import time

import cv2
import grpc
import numpy as np
import torch
from lerobot.policies.act.modeling_act import ACTPolicy, ACTTemporalEnsembler
from lerobot.policies.factory import make_pre_post_processors
from safetensors import safe_open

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


def center_base_on_chamber(observation, action):
    """Use a confident head-camera detection to limit sideways approach drift."""
    rgb = observation["first_person_camera_rgb"]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    mask = (gray[135:375] < 40).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), dtype=np.uint8))
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    candidates = []
    for index, (x, y, width, height, area) in enumerate(stats[1:], start=1):
        if (110 <= width <= 340 and 18 <= height <= 95 and width >= 2.5 * height
                and area >= 0.55 * width * height and x > 4 and x + width < rgb.shape[1] - 4
                and 240 <= y + 135 <= 350 and y + height < mask.shape[0] - 1):
            candidates.append(index)
    if not candidates:
        return
    panel = max(candidates, key=lambda index: stats[index, cv2.CC_STAT_AREA])
    center_x = centers[panel, 0]
    wheels = action[16:20]
    lateral_sign = np.array([-1, 1, 1, -1], dtype=np.float32)
    policy_lateral = float(wheels @ lateral_sign) / 4
    # The approach demonstrations place the chamber face slightly right of image center.
    visual_lateral = np.clip((0.52 * rgb.shape[1] - center_x) / 210, -0.35, 0.35)
    wheels += (0.65 * (visual_lateral - policy_lateral)) * lateral_sign


class ChamberACT:
    def __init__(self, checkpoint, device, frequency, count, ensemble_window=None, opening_head=None,
                 center_chamber_base=False):
        os.environ["HF_HUB_OFFLINE"] = "1"
        self.policy = ACTPolicy.from_pretrained(checkpoint, local_files_only=True, strict=True).to(device).eval()
        config = self.policy.config
        if config.temporal_ensemble_coeff is None or config.output_features["action"].shape != (20,):
            raise ValueError("Expected the ECM ACT checkpoint with temporal ensembling and 20 actions")
        config.device = device
        if opening_head is not None:
            with (checkpoint / "model.safetensors").open("rb") as stream:
                checksum = hashlib.file_digest(stream, "sha256").hexdigest()
            with safe_open(opening_head, framework="pt", device="cpu") as update:
                if (update.metadata() or {}).get("base_sha256") != checksum:
                    raise ValueError("Opening action-head update was fitted to a different ACT checkpoint")
                head = self.policy.model.action_head
                with torch.no_grad():
                    head.weight.add_(update.get_tensor("weight").to(head.weight))
                    head.bias.add_(update.get_tensor("bias").to(head.bias))
        self.preprocess, self.postprocess = make_pre_post_processors(
            config,
            pretrained_path=str(checkpoint),
            preprocessor_overrides={"device_processor": {"device": device}},
        )
        self.ensemble_window = config.chunk_size if ensemble_window is None else ensemble_window
        if not 1 <= self.ensemble_window <= config.chunk_size:
            raise ValueError(f"Ensemble window must be between 1 and {config.chunk_size}")
        self.ensemblers = [
            ACTTemporalEnsembler(config.temporal_ensemble_coeff, self.ensemble_window)
            for _ in range(count)
        ]
        self.frequency = frequency
        self.center_chamber_base = center_chamber_base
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
            chunks = self.policy.predict_action_chunk(batch)[:, :self.ensemble_window]
            rows = torch.cat([
                self.ensemblers[index].update(chunks[slot:slot + 1]) for slot, index in enumerate(due)
            ])
            actions = self.postprocess(rows).float().cpu().numpy()
            if actions.shape != (len(due), 20) or not np.isfinite(actions).all():
                raise ValueError("Checkpoint must return one finite 20-element action per observation")
            if self.center_chamber_base:
                for slot, index in enumerate(due):
                    center_base_on_chamber(observations[index], actions[slot])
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
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, len(transition.observations),
                            ensemble_window=args.ensemble_window, opening_head=args.opening_head,
                            center_chamber_base=args.center_chamber_base)
        print(f"ACT connected to {endpoint} for {len(transition.observations)} environment(s), "
              f"ensemble window {policy.ensemble_window}", flush=True)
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
    parser.add_argument("--ensemble-window", type=int, help="Number of successive ACT predictions to blend")
    parser.add_argument("--opening-head", type=Path, help="Optional fitted action-head update")
    parser.add_argument("--center-chamber-base", action="store_true", help="Enable head-camera lateral correction")
    parser.add_argument("--smoke", action="store_true", help="Check offline inference without starting a simulator")
    args = parser.parse_args()
    if not args.checkpoint.is_dir() or not (args.checkpoint / "model.safetensors").is_file():
        parser.error("--checkpoint must be a local directory containing model.safetensors")
    if args.max_steps < 1 or args.ready_timeout < 1 or not 1 <= args.policy_hz <= CONTROL_HZ:
        parser.error("step count and timeout must be positive; policy frequency must be 1–50 Hz")
    if args.smoke:
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, 2,
                            ensemble_window=args.ensemble_window, opening_head=args.opening_head,
                            center_chamber_base=args.center_chamber_base)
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
