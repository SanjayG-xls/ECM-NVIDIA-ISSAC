"""Run the organizer's ECM ACT checkpoint as a local gRPC policy client."""

import argparse
import hashlib
from itertools import count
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


def locate_chamber_front(rgb):
    """Estimate the chamber's front-panel center, apparent width and tilt."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    mask = (gray[155:470] < 52).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), dtype=np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    panels = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 2200:
            continue
        (x, y), (width, height), tilt = cv2.minAreaRect(contour)
        if width < height:
            width, height, tilt = height, width, tilt + 90
        tilt = (tilt + 90) % 180 - 90
        if (95 <= width <= 325 and 16 <= height <= 85 and width >= 2.4 * height
                and 255 <= y + 155 <= 447 and abs(tilt) <= 42 and area >= 0.49 * width * height):
            panels.append((area, x, width, tilt, y + 155))
    return max(panels, default=None)


class BimanualLidSupport:
    """Coordinate a brace and shared lift using the standard wrist observations."""

    def __init__(self, visual_alignment=False):
        self.visual_alignment = visual_alignment
        self.phase = "approach"
        self.ready_time = 0.0
        self.phase_time = 0.0
        self.lift_height = 0.0
        self.right_wrist = None
        self.wrist_lateral = None
        self.support_lateral = None
        self.panel = None
        self.panel_age = 0.0

    def align_base(self, observation, wheels, dt):
        panel = locate_chamber_front(observation["first_person_camera_rgb"])
        if panel is not None:
            measurement = np.asarray(panel[1:], dtype=np.float32)
            self.panel = measurement if self.panel_age > 0.35 or self.panel is None else 0.7 * self.panel + 0.3 * measurement
            self.panel_age = 0.0
        else:
            self.panel_age += dt
            if self.panel is None:
                return False
        x, width, tilt, y = self.panel
        forward, lateral, yaw = np.clip(
            [(165 - width) / 340, (305 - x) / 370, -tilt / 110],
            [-0.18, -0.30, -0.16], [0.18, 0.30, 0.16],
        )
        if abs(x - 305) > 70:
            # A panel near the image edge can be clipped. Center it before
            # treating its apparent width as a distance observation.
            forward, yaw = min(forward, 0), 0.0
        close_to_image_edge = width >= 205 or y >= 388
        if close_to_image_edge:
            forward = min(forward, -0.12)
        if self.panel_age > 0.35:
            forward = -0.12 if close_to_image_edge and self.panel_age <= 1.4 else 0.0
            yaw = 0.0
            lateral = np.clip(lateral, -0.18, 0.18) if self.panel_age <= 1.4 else 0.0
        wheels[:] = [forward - lateral - yaw, forward + lateral + yaw,
                     forward + lateral - yaw, forward - lateral + yaw]
        return self.panel_age <= 0.18 and abs(x - 305) <= 33 and 130 <= width <= 196 and abs(tilt) <= 13 and y < 388

    def update(self, observation, action, dt):
        # These targets are in the robot root frame. The measured wrist heights
        # and their separation are observed in the evaluator's world axes.
        left, right = action[:3], action[7:10]
        wrist = observation["eef_pos"]
        if not np.isfinite(wrist).all() or self.phase == "done":
            return
        left_height, right_height = wrist[:, 2]
        wrist_distance = np.linalg.norm(wrist[0, :2] - wrist[1, :2])
        wheels = action[16:20]
        if self.phase == "approach":
            aligned = not self.visual_alignment or self.align_base(observation, wheels, dt)
            ready = (aligned and right_height >= 1.26 and left_height >= 1.16 and right[2] >= 1.28
                     and 0.23 <= (left[0] + right[0]) / 2 <= 0.55
                     and 0.40 <= wrist_distance <= 0.86 and np.max(np.abs(wheels)) < 0.30)
            self.ready_time = self.ready_time + dt if ready else 0.0
            if self.ready_time < 0.16:
                return
            self.phase = "brace"
            self.ready_time = 0.0
            self.right_wrist = right.copy()
            center = np.clip((left[1] + right[1]) / 2, -0.06, 0.06)
            self.wrist_lateral = action[[1, 8]]
            self.support_lateral = center + np.array([0.365, -0.365], dtype=np.float32)

        self.phase_time += dt
        # Carry lateral setpoints across updates to achieve the shared spacing
        # while limiting wrist speed, independent of the ACT lateral targets.
        self.wrist_lateral += np.clip(self.support_lateral - self.wrist_lateral, -0.24 * dt, 0.24 * dt)
        left[1], right[1] = self.wrist_lateral
        if self.phase == "brace":
            right[0], right[2] = self.right_wrist[[0, 2]]
            left[2] = np.clip(left[2], right[2] - 0.10, right[2] - 0.025)
            wheels *= 0.2
            braced = wrist_distance >= 0.60 and left_height >= right_height - 0.13
            self.ready_time = self.ready_time + dt if braced else 0.0
            if self.phase_time >= 0.35 and self.ready_time >= 0.16:
                self.phase = "lift"
                self.phase_time = 0.0
                self.lift_height = max(float(left[2]), float(right[2]))
            elif self.phase_time >= 2.2:
                self.phase = "done"
            return

        fore_aft_midpoint = (left[0] + right[0]) / 2
        offset = np.clip((left[0] - right[0]) / 2, -0.06, 0.06)
        left[0], right[0] = fore_aft_midpoint + offset, fore_aft_midpoint - offset
        self.lift_height = min(self.lift_height + 0.18 * dt, 1.53)
        left[2], right[2] = self.lift_height - 0.022, self.lift_height
        # Project the base command onto forward translation while lifting.
        wheels[:] = np.clip(wheels.mean(), -0.035, 0.10)
        if self.phase_time >= 3.0:
            self.phase = "done"


class ChamberACT:
    def __init__(self, checkpoint, device, frequency, count, ensemble_window=None, opening_head=None,
                 center_chamber_base=False, bimanual_lid=False, bimanual_visual_align=False):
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
        self.bimanual_visual_align = bimanual_visual_align
        self.lid_support = [BimanualLidSupport(bimanual_visual_align) for _ in range(count)] if bimanual_lid else None
        self.age = np.zeros(count, dtype=np.int64)
        self.actions = np.zeros((count, 20), dtype=np.float32)
        self.inferences = 0

    def reset(self, index):
        self.age[index] = 0
        self.ensemblers[index].reset()
        if self.lid_support is not None:
            self.lid_support[index] = BimanualLidSupport(self.bimanual_visual_align)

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
            if self.lid_support is not None:
                for slot, index in enumerate(due):
                    support = self.lid_support[index]
                    previous_phase = support.phase
                    observation = observations[index]
                    support.update(observation, actions[slot], 1 / self.frequency)
                    if support.phase != previous_phase:
                        wrists = observation["eef_pos"]
                        distance = np.linalg.norm(wrists[0, :2] - wrists[1, :2])
                        print(f"Bimanual env {index}: {support.phase} at step {self.age[index]}, "
                              f"wrist separation {distance:.3f} m", flush=True)
            self.actions[due] = actions
            self.inferences += len(due)
        self.age += 1
        return self.actions.copy()


def evaluator_actions(legacy_actions):
    """Project the checkpoint's four wheel channels into the host velocity interface."""
    w1, w2, w3, w4 = legacy_actions[:, 16:20].astype(np.float64).T
    base = np.stack((w1 + w2 + w3 + w4, -w1 + w2 + w3 - w4,
                     -w1 + w2 - w3 + w4), axis=1) / 4
    return np.concatenate((legacy_actions[:, :16], base.astype(np.float32)), axis=1)


def run_live(args):
    endpoint = os.environ["ECM27_EVAL_ENDPOINT"]
    with grpc.insecure_channel(endpoint, options=[("grpc.max_receive_message_length", OBSERVATION_LIMIT)]) as channel:
        grpc.channel_ready_future(channel).result(timeout=args.ready_timeout)
        client = PolicyClient(channel)
        transition = client.get_observation(pb.Empty(), timeout=30)
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, len(transition.observations),
                            ensemble_window=args.ensemble_window, opening_head=args.opening_head,
                            center_chamber_base=args.center_chamber_base, bimanual_lid=args.bimanual_lid,
                            bimanual_visual_align=args.bimanual_visual_align)
        print(f"ACT connected to {endpoint} for {len(transition.observations)} environment(s), "
              f"ensemble window {policy.ensemble_window}", flush=True)
        start = time.monotonic()
        steps = count(1) if args.max_steps is None else range(1, args.max_steps + 1)
        for step in steps:
            for index, (terminated, truncated) in enumerate(zip(transition.terminated, transition.truncated)):
                if terminated or truncated:
                    policy.reset(index)
            actions = evaluator_actions(policy.act([decode(obs) for obs in transition.observations]))
            request = pb.ActionBatch(actions=[pb.Action(values=row) for row in actions])
            try:
                transition = client.step(request, timeout=120)
            except grpc.RpcError as error:
                if (error.code() != grpc.StatusCode.FAILED_PRECONDITION
                        or error.details() != "episode timed out; call GetObservation before Step"):
                    raise
                transition = client.get_observation(pb.Empty(), timeout=30)
                for index in range(len(transition.observations)):
                    policy.reset(index)
                continue
            if step == 1 or step % 100 == 0 or step == args.max_steps:
                print(f"Accepted {step}/{args.max_steps} steps; {policy.inferences} ACT queries; "
                      f"{step / (time.monotonic() - start):.1f} steps/s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True, help="Local pretrained_model directory")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--max-steps", type=int, help="Bound the number of steps for a local test")
    parser.add_argument("--ready-timeout", type=int, default=150)
    parser.add_argument("--policy-hz", type=int, default=30)
    parser.add_argument("--ensemble-window", type=int, help="Number of successive ACT predictions to blend")
    parser.add_argument("--opening-head", type=Path, help="Optional fitted action-head update")
    parser.add_argument("--center-chamber-base", action="store_true", help="Enable head-camera lateral correction")
    parser.add_argument("--bimanual-lid", action="store_true", help="Enable a wrist-feedback brace and shared lift")
    parser.add_argument("--bimanual-visual-align", action="store_true", help="Align the base by the head camera before the brace")
    parser.add_argument("--smoke", action="store_true", help="Check offline inference without starting a simulator")
    args = parser.parse_args()
    if not args.checkpoint.is_dir() or not (args.checkpoint / "model.safetensors").is_file():
        parser.error("--checkpoint must be a local directory containing model.safetensors")
    if (args.max_steps is not None and args.max_steps < 1) or args.ready_timeout < 1 or not 1 <= args.policy_hz <= CONTROL_HZ:
        parser.error("step count and timeout must be positive; policy frequency must be 1–50 Hz")
    if args.bimanual_visual_align and not args.bimanual_lid:
        parser.error("--bimanual-visual-align requires --bimanual-lid")
    if args.smoke:
        policy = ChamberACT(args.checkpoint, args.device, args.policy_hz, 2,
                            ensemble_window=args.ensemble_window, opening_head=args.opening_head,
                            center_chamber_base=args.center_chamber_base, bimanual_lid=args.bimanual_lid,
                            bimanual_visual_align=args.bimanual_visual_align)
        image = {name: np.full(FIELD_SHAPES[name][1], 128, dtype=np.uint8) for name in CAMERAS}
        obs = {**image, "joint_pos": np.zeros(77, dtype=np.float32), "eef_pos": np.zeros((2, 3), dtype=np.float32)}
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
