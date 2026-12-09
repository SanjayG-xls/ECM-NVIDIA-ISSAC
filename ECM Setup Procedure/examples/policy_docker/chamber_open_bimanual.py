"""Image-based chamber pose estimation and a coordinated Galbot lid opener."""

import argparse
from collections import deque
from dataclasses import dataclass
from itertools import count
import os
from pathlib import Path
import json

import cv2
import grpc
import numpy as np
from scipy.spatial.transform import Rotation

from examples.policy_docker.example_policy import decode
from robofinals.distributed import policy_v1_pb2 as pb
from robofinals.distributed.grpc_policy import PolicyClient

DT = 0.02
HEAD_INTRINSICS = np.array([[198.967, 0, 320], [0, 198.967, 240], [0, 0, 1]])
LEGS = ((1, 0, .93), (2, 5, 2.50), (3, 46, 1.56), (4, 47, 0), (5, 48, 0))
HEAD = ((1, 49, 0), (2, 52, .35))
LEFT = ((1, 50, 1.134464), (2, 53, -1.308997), (3, 55, -.52359878),
        (4, 57, -1.57079633), (5, 59, 0), (6, 61, 0), (7, 63, 0))
RIGHT = ((1, 51, -1.134464), (2, 54, 1.308997), (3, 56, .52359878),
         (4, 58, 1.57079633), (5, 60, 0), (6, 62, 0), (7, 64, 0))
STOWED_WRISTS = np.array([[.15, .29, 1.12], [.15, -.29, 1.12]])


def transform(position, quaternion):
    out = np.eye(4)
    out[:3, :3] = Rotation.from_quat(quaternion).as_matrix()
    out[:3, 3] = position
    return out


# Joint transforms are read from the published Galbot URDF-equivalent USD.
JOINTS = {
    name: (transform(*values[0]), np.linalg.inv(transform(*values[1])))
    for name, values in json.loads(Path(__file__).with_name("galbot_kinematics.json").read_text()).items()
}
HEAD_MOUNT = transform(
    (.082781626, -.053015078, .031427263), (-.094725615, .702703943, .094480690, .698790116)
)


def chain(joints, links, name, start=None):
    out = np.eye(4) if start is None else start.copy()
    for number, index, reference in links:
        parent, child = JOINTS[f"{name}_joint{number}"]
        turn = np.eye(4)
        turn[:3, :3] = Rotation.from_rotvec([0, 0, joints[index] + reference]).as_matrix()
        out = out @ parent @ turn @ child
    return out


def robot_frames(obs):
    joints = obs["joint_pos"]
    torso = chain(joints, LEGS, "leg")
    head = chain(joints, HEAD, "head", torso) @ HEAD_MOUNT
    left = chain(joints, LEFT, "left_arm", torso)
    right = chain(joints, RIGHT, "right_arm", torso)
    wrists = [left, right]
    # The observation publishes the tool frame, rotated 180° about the raw
    # arm-link X axis. Use the raw-link convention for the FK comparison.
    tool_to_link = np.diag([1., -1., -1., 1.])
    roots = [transform(position, orientation) @ tool_to_link @ np.linalg.inv(wrist)
             for position, orientation, wrist in zip(obs["eef_pos"], obs["eef_quat"], wrists)]
    rotation = Rotation.from_matrix(np.stack([root[:3, :3] for root in roots])).mean().as_matrix()
    origin = np.mean([root[:3, 3] for root in roots], axis=0)
    return head, wrists, rotation, origin


@dataclass
class Panel:
    center_x: float
    endpoints: np.ndarray
    clipped: bool
    area: float


def panels(rgb):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    mask = (gray < 48).astype(np.uint8)
    mask[:165] = 0
    mask[460:] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 900:
            continue
        (x, y), dimensions, _ = cv2.minAreaRect(contour)
        height, width = sorted(dimensions)
        if not (width > 75 and width > 2.25 * height and 190 < y < 435 and area > .56 * width * height):
            continue
        hull = cv2.convexHull(contour)
        perimeter = cv2.arcLength(hull, True)
        for epsilon in (.012, .018, .025, .032, .04, .05):
            quad = cv2.approxPolyDP(hull, epsilon * perimeter, True).reshape(-1, 2)
            if len(quad) != 4:
                continue
            pts = quad[np.argsort(quad[:, 0])]
            top = np.array([pts[:2][pts[:2, 1].argmin()], pts[2:][pts[2:, 1].argmin()]])
            clipped = pts[:, 0].min() < 6 or pts[:, 0].max() > 634 or pts[:, 1].max() > 453
            if top[1, 0] - top[0, 0] >= 55:
                found.append(Panel(float(x), top, bool(clipped), area))
            break
    return sorted(found, key=lambda panel: panel.area, reverse=True)


def front_pose(camera, panel):
    if panel.clipped:
        return None
    pixels = np.c_[panel.endpoints, np.ones(2)]
    rays = (camera[:3, :3] @ np.linalg.solve(HEAD_INTRINSICS, pixels.T)).T
    if np.max(rays[:, 2]) >= -.10:
        return None
    rays /= -rays[:, 2:]
    # Effective visible dark edge width measured on the released geometry.
    points = camera[:3, 3] + rays * (.475 / np.linalg.norm(rays[1] - rays[0]))
    across = (points[1] - points[0]) / .475
    forward = np.array([-across[1], across[0], 0.0])
    if forward[0] < 0:
        forward = -forward
    toward_robot = points.mean(0) + .055 * across
    if not (.95 <= toward_robot[2] <= 1.19 and np.linalg.norm(toward_robot[:2]) < 1.7):
        return None
    return toward_robot, forward


def unit_xy(vector):
    result = np.array([vector[0], vector[1], 0.0])
    return result / max(np.linalg.norm(result), 1e-7)


def bound(vector, limit):
    return vector * min(1.0, limit / max(np.linalg.norm(vector), 1e-7))


def underside_fraction(rgb):
    """Estimate visible dark lid underside above the gripper in a wrist view."""
    height, width = rgb.shape[:2]
    roi = rgb[:int(.60 * height), int(.18 * width):int(.82 * width)]
    return float((roi.max(axis=2) < 80).mean())


class Opener:
    def __init__(self, robust_align=False):
        self.robust_align = robust_align
        self.phase = "align"
        self.ticks = 0
        self.phase_age = 0
        self.front = None
        self.forward = None
        self.horizontal_hint = 0.0
        self.good_frames = 0
        self.ready_frames = 0
        self.commanded = None
        self.commanded_rotations = None
        self.hold_rotations = None
        self.lift_progress = 0.0
        self.failures = 0
        self.turning = False
        self.brace_lost_frames = 0
        self.initial_forward = None
        self.recovery_origin = None
        self.recovery_ticks = 0
        self.centered_estimates = deque(maxlen=9)

    def change(self, phase):
        self.phase = phase
        self.phase_age = 0
        self.ready_frames = 0
        print(f"lid policy step {self.ticks}: {phase}", flush=True)

    def observe_front(self, obs, camera, orientation, origin):
        for panel in panels(obs["first_person_camera_rgb"]):
            self.horizontal_hint = np.clip((320 - panel.center_x) / 240, -.3, .3)
            fit = front_pose(camera, panel)
            if fit is None:
                continue
            center, direction = fit
            center = orientation @ center + origin
            direction = unit_xy(orientation @ direction)
            if self.front is not None and (np.linalg.norm(center - self.front) > .16
                                           or direction @ self.forward < .83):
                continue
            if self.front is None:
                self.front, self.forward = center, direction
            else:
                self.front = .88 * self.front + .12 * center
                self.forward = unit_xy(.88 * self.forward + .12 * direction)
            if self.robust_align and abs(panel.center_x - 320) < 65:
                self.centered_estimates.append(center)
                if len(self.centered_estimates) >= 5:
                    self.front = .4 * self.front + .6 * np.median(self.centered_estimates, axis=0)
            self.good_frames += 1
            return

    def step(self, obs):
        self.ticks += 1
        self.phase_age += 1
        camera, arms, orientation, origin = robot_frames(obs)
        wrists = np.stack([arm[:3, 3] for arm in arms])
        if self.commanded is None:
            self.commanded = wrists.copy()
            self.hold_rotations = [arm[:3, :3] for arm in arms]
            self.commanded_rotations = self.hold_rotations.copy()
            self.initial_forward = unit_xy(orientation[:, 0])

        out = np.zeros(19, dtype=np.float32)
        out[14:16] = 1
        targets = self.commanded.copy()
        rotations = self.hold_rotations
        # Refine the clipped, oblique initial estimate once the camera is
        # square to the fixture. Freeze the target when the hands enter view.
        if self.phase in ("align", "dock"):
            self.observe_front(obs, camera, orientation, origin)
        if self.front is None:
            # Move out and across before advancing on a clipped target.
            targets = STOWED_WRISTS
            out[16:19] = (-.12, self.horizontal_hint or .18, 0)
            if self.robust_align and self.phase_age > 135:
                out[16:19] = self.reacquire(orientation, origin)
            elif self.phase_age > 240:
                out[16:19] = (-.08, .12, .06)
        else:
            targets, rotations, base, grip = self.manipulate(obs, orientation, origin, wrists)
            out[16:19] = base
            out[14:16] = grip
        if self.phase == "align" and self.ticks < 45:
            out[16:19] = 0

        for i, start in enumerate((0, 7)):
            self.commanded[i] += bound(targets[i] - self.commanded[i], .36 * DT)
            current = self.commanded_rotations[i]
            angular_step = Rotation.from_matrix(current.T @ rotations[i]).as_rotvec()
            self.commanded_rotations[i] = current @ Rotation.from_rotvec(bound(angular_step, 1.55 * DT)).as_matrix()
            out[start:start + 3] = self.commanded[i]
            out[start + 3:start + 7] = Rotation.from_matrix(self.commanded_rotations[i]).as_quat()
        if not np.isfinite(out).all():
            raise ValueError("Non-finite chamber command")
        return out

    def reacquire(self, orientation, origin):
        if self.recovery_origin is None:
            self.recovery_origin = origin.copy()
            print(f"lid policy step {self.ticks}: backing away to reacquire the panel", flush=True)
        self.recovery_ticks += 1
        forward = self.initial_forward
        toward_heading = orientation.T @ forward
        heading_error = np.arctan2(toward_heading[1], toward_heading[0])
        backed_off = float((self.recovery_origin - origin) @ forward)
        left = np.array([-forward[1], forward[0], 0.0])
        yaw = np.clip(2.3 * heading_error, -.65, .65)
        if backed_off < .20 and self.recovery_ticks < 95:
            velocity = -.20 * forward
        elif abs(heading_error) > .16:
            velocity = np.zeros(3)
        else:
            velocity = np.copysign(.16, self.horizontal_hint or 1) * left
        return np.r_[(orientation.T @ velocity)[:2], yaw]

    def manipulate(self, obs, orientation, origin, wrists):
        forward = self.forward
        right = np.array([forward[1], -forward[0], 0.0])
        frame = np.stack([right, forward, [0, 0, 1.0]], axis=1)
        phase = self.phase
        views = np.array([underside_fraction(obs[name]) for name in ("left_hand_camera_rgb", "right_hand_camera_rgb")])
        distance = .56 if phase == "align" else .40 - .21 * self.lift_progress**2
        root_target = self.front - distance * forward
        error = orientation.T @ (root_target - origin)
        heading = orientation.T @ forward
        yaw_error = np.arctan2(heading[1], heading[0])
        distance_error = np.linalg.norm(error[:2])
        if phase == "align":
            # Complete translation first. The short in-place turn prevents
            # the heading controller from fighting lateral wheel slip.
            self.turning = distance_error < (.20 if self.turning else .095)
            velocity = np.zeros(2) if self.turning else bound(1.5 * error[:2], .27)
            yaw = 0.0
            if self.turning and abs(yaw_error) > .085:
                yaw = np.copysign(np.clip(3.5 * abs(yaw_error), .40, 1.25), yaw_error)
            base = np.r_[velocity, yaw]
        else:
            base = np.r_[bound(1.25 * error[:2], .16), np.clip(2.2 * yaw_error, -.48, .48)]
        if phase == "align":
            if self.ticks % 100 == 0:
                print(f"alignment {self.ticks}: position error {np.linalg.norm(error[:2]):.3f} m, "
                      f"heading error {np.degrees(yaw_error):.1f} deg", flush=True)
            aligned = self.good_frames >= 8 and distance_error < .125 and abs(yaw_error) < .16
            self.ready_frames = self.ready_frames + 1 if aligned else 0
            if self.ready_frames >= 8:
                print(f"front estimate at arm start: {np.round(self.front, 3).tolist()}", flush=True)
                self.change("dock")
            return STOWED_WRISTS, self.hold_rotations, base, (1, 1)
        if phase == "dock":
            if distance_error < .055 and abs(yaw_error) < .20:
                self.change("preposition")
            return STOWED_WRISTS, self.hold_rotations, base, (1, 1)
        # The left finger hooks under the handle. The right finger braces
        # farther back on the underside, reducing the span the arms must track.
        hinge = np.array([0., .709, .059])
        contact = np.array([[-.236, .065, .112], [.228, .124, .045]])
        lead_progress = min(self.phase_age * DT / 4.5, .23) if phase == "lead" else 0.
        curve = max(self.lift_progress, lead_progress)
        angles = np.array([.92 * curve, .92 * curve])
        contact_frame = np.stack([
            hinge + Rotation.from_rotvec([-angle, 0, 0]).apply(pad - hinge)
            for angle, pad in zip(angles, contact)
        ])
        # Fit the tool direction to the reachable poses in the reference
        # openings while computing pad positions directly from the lid model.
        left_pitch = np.clip(curve / .5, 0, 1)
        left_pose = np.array([-.45, .75, .38, -.28]) * (1-left_pitch) + np.array([-.45,.88,.12,-.03]) * left_pitch
        right_pose = [-.84, .49, -.08, .21]
        tool_rotations = Rotation.from_quat([left_pose, right_pose])
        pad_offset = []
        for tool in tool_rotations:
            pads = tool.apply([[-.255,.067,0],[-.255,-.067,0]])
            pad_offset.append(pads[pads[:, 2].argmin()])
        wrist = contact_frame - np.array(pad_offset)
        if phase == "preposition":
            wrist[:, 1] -= .115
            wrist[:, 2] -= .042
        elif phase == "lead":
            wrist[1, 1] -= .13
            wrist[1, 2] -= .030
        elif phase in ("brace", "lift"):
            # Apply a small forward correction to the side whose camera
            # loses the underside while the opposite wrist still sees it.
            correction = (views < .12) & (views[::-1] > .26)
            wrist[:,1] += correction * .019
            wrist[:,2] -= correction * .009
        expected = self.front + wrist @ frame.T
        targets = (expected - origin) @ orientation
        rotations = [orientation.T @ frame @ pose for pose in tool_rotations.as_matrix()]
        error_by_arm = np.linalg.norm(targets - wrists, axis=1)
        grip = (1, 1)
        if phase == "preposition" and (np.max(error_by_arm) < .045 or self.phase_age >= 150):
            self.change("lead")
        elif phase == "lead" and self.phase_age >= 62:
            self.lift_progress = lead_progress
            self.change("brace")
        elif phase == "brace":
            visible = np.std(obs["left_hand_camera_rgb"]) > 15 and np.std(obs["right_hand_camera_rgb"]) > 15
            ready = visible and np.max(error_by_arm) < .145
            self.ready_frames = self.ready_frames + 1 if ready else 0
            if self.ready_frames >= 8 or self.phase_age >= 110:
                self.change("lift")
        elif phase == "lift":
            strength = (1.0 if views.min() >= .12 else .65)
            if np.max(error_by_arm) < .17:
                self.lift_progress = min(1.0, self.lift_progress + DT * strength / 2.1)
                self.brace_lost_frames = 0
            else:
                self.brace_lost_frames += 1
                if self.brace_lost_frames >= 100 and self.failures == 0 and self.lift_progress < .12:
                    self.failures += 1
                    self.lift_progress = 0.0
                    self.brace_lost_frames = 0
                    self.change("preposition")
            if self.lift_progress >= 1.0:
                self.change("hold")
        return targets, rotations, base, grip


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-steps", type=int, help="Stop after this many accepted actions for a local run")
    parser.add_argument("--robust-align", action="store_true",
                        help="Use bounded visual reacquisition and centered pose refinement")
    args = parser.parse_args()
    endpoint = os.environ["ECM27_EVAL_ENDPOINT"]
    cv2.setNumThreads(1)
    with grpc.insecure_channel(endpoint, options=[("grpc.max_receive_message_length", 64 * 1024 * 1024)]) as channel:
        grpc.channel_ready_future(channel).result(timeout=170)
        client = PolicyClient(channel)
        observation = client.get_observation(pb.Empty(), timeout=30)
        policies = [Opener(args.robust_align) for _ in observation.observations]
        steps = count() if args.max_steps is None else range(args.max_steps)
        for step in steps:
            actions = [None] * len(policies)
            while True:
                for i, (obs, terminated, truncated) in enumerate(
                    zip(observation.observations, observation.terminated, observation.truncated)
                ):
                    if terminated or truncated:
                        policies[i] = Opener(args.robust_align)
                        actions[i] = None
                    if actions[i] is None:
                        actions[i] = pb.Action(values=policies[i].step(decode(obs)))
                try:
                    observation = client.step(pb.ActionBatch(actions=actions), timeout=30)
                except grpc.RpcError as failure:
                    if (
                        failure.code() != grpc.StatusCode.FAILED_PRECONDITION
                        or failure.details() != "episode timed out; call GetObservation before Step"
                    ):
                        raise
                    observation = client.get_observation(pb.Empty(), timeout=30)
                else:
                    break
            if step == 0 or (step + 1) % 100 == 0:
                limit = "" if args.max_steps is None else f"/{args.max_steps}"
                print(f"Accepted {step + 1}{limit} policy steps", flush=True)


if __name__ == "__main__":
    main()
