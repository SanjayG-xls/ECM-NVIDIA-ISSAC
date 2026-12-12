"""Vision-guided Galbot chamber opening and disk extraction."""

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
from examples.policy_docker.packing_motion import PackingMotion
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
RIGHT_CAMERA_ROTATION = Rotation.from_quat(
    (.592135017, -.586028699, .383971457, -.398136165)
).as_matrix()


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


def locate_disk(rgb, camera, estimate, frame):
    """Fit the projected disk edge near the chamber-relative starting estimate."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    offsets = np.arange(-3, 4) * .012
    x, y = np.meshgrid(offsets, offsets)
    candidates = estimate + np.stack([x.ravel(), y.ravel()], axis=1) @ frame[:, :2].T
    angles = np.arange(24) * (2 * np.pi / 24)
    circle = np.c_[np.cos(angles), np.sin(angles)] @ frame[:, :2].T
    rings = candidates[:, None, None, :] + np.array([.128, .172])[None, :, None, None] * circle
    points = (rings - camera[:3, 3]) @ camera[:3, :3]
    projected = points @ HEAD_INTRINSICS.T
    pixels = projected[..., :2] / np.maximum(projected[..., 2:], .01)
    uv = np.rint(pixels).astype(int)
    height, width = gray.shape
    valid = (points[..., 2] > .1) & (uv[..., 0] >= 0) & (uv[..., 0] < width)
    valid &= (uv[..., 1] >= 0) & (uv[..., 1] < height)
    colors = gray[uv[..., 1].clip(0, height - 1), uv[..., 0].clip(0, width - 1)]
    contrast = np.where(valid.all(axis=1), colors[:, 0] - colors[:, 1], 0)
    score = np.median(contrast, axis=1) - 50 * np.hypot(x.ravel(), y.ravel())
    best = int(score.argmax())
    return candidates[best] if score[best] >= 9 else None


def tab_edge_x(rgb):
    """Find the high-contrast, nearly vertical edge of the disk tab."""
    gray = cv2.cvtColor(rgb[84:158, 30:185], cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), .7)
    lines = cv2.HoughLinesP(cv2.Canny(blur, 30, 100), 1, np.pi / 180, 12,
                           minLineLength=18, maxLineGap=6)
    if lines is None:
        return None
    best = None
    best_score = 0
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        if y2 < y1:
            x1, y1, x2, y2 = x2, y2, x1, y1
        if y1 > 27 or y2 - y1 < 19 or abs(x2 - x1) * 2 > y2 - y1:
            continue
        if min(x1, x2) < 4 or max(x1, x2) >= gray.shape[1] - 4:
            continue
        rows = np.arange(y1, y2 + 1)
        columns = np.rint(np.linspace(x1, x2, len(rows))).astype(int)
        contrast = np.median(blur[rows, columns - 3].astype(float) - blur[rows, columns + 3])
        if contrast >= 40 and contrast * len(rows) > best_score:
            best_score = contrast * len(rows)
            best = 30 + (x1 + x2) / 2
    return best


class Extractor(Opener):
    """Keep the left hand at the lid and grasp the disk with the right hand."""

    # Right-wrist tab edge in the 224-pixel image.
    tab_target_x = 92
    tab_tolerance = 12
    tab_gain = .00048
    tab_limit = .009
    grasp_timeout = 95
    guarded_withdrawal = False
    stationary_withdrawal = False

    # Right arm-link targets in metres from the disk center, with XYZW
    # orientations in the chamber frame, fitted to the organizer's replay.
    poses = {
        "clear": ((.37, -.17, .35), (.884, -.428, .063, -.176)),
        "above": ((.30, .015, .43), (.925, -.288, .165, -.185)),
        "align_disk": ((.22, .015, .34), (.845, .032, .529, .069)),
        "grasp": ((.195, .015, .232), (.765, -.138, .578, .249)),
        "test_lift": ((.214, -.009, .326), (.825, -.137, .510, .200)),
        "lift_disk": ((.255, -.04, .452), (.934, -.192, .299, .039)),
        "withdraw": ((.29, -.66, .455), (.908, -.334, .249, .038)),
    }

    def __init__(self, robust_align=False):
        super().__init__(robust_align)
        self.disk_estimates = deque(maxlen=7)
        self.disk = None
        self.left_support = None
        self.grasp_attempt = 0
        self.last_grasp_position = None
        self.test_grip_samples = deque(maxlen=12)
        self.grasp_correction = np.zeros(3)
        self.last_tab_error = None
        self.withdraw_position = None
        self.withdraw_rotation = None
        self.tab_template = None
        self.grip_votes = deque(maxlen=5)

    def manipulate(self, obs, orientation, origin, wrists):
        if self.phase == "hold" and self.phase_age >= 70:
            self.left_support = (origin + orientation @ self.commanded[0],
                                 orientation @ self.commanded_rotations[0])
            self.change("clear")
        if self.left_support is None:
            return super().manipulate(obs, orientation, origin, wrists)

        phase = self.phase
        right = np.array([self.forward[1], -self.forward[0], 0.])
        frame = np.stack([right, self.forward, [0., 0., 1.]], axis=1)
        estimate = self.front + frame @ np.array([0., .363, -.101])
        if phase in ("clear", "dock_for_disk") and self.ticks % 8 == 0:
            camera = (chain(obs["joint_pos"], HEAD, "head", chain(obs["joint_pos"], LEGS, "leg"))
                      @ HEAD_MOUNT)
            camera[:3, :3] = orientation @ camera[:3, :3]
            camera[:3, 3] = origin + orientation @ camera[:3, 3]
            detected = locate_disk(obs["first_person_camera_rgb"], camera, estimate, frame)
            if detected is not None:
                self.disk_estimates.append(detected)
        if self.disk is None:
            disk = np.median(self.disk_estimates, axis=0) if self.disk_estimates else estimate
        else:
            disk = self.disk

        docking = phase in ("dock_for_disk", "above", "align_disk", "grasp", "close_disk",
                            "test_lift", "lift_disk", "withdraw", "disk_held")
        base = np.zeros(3)
        if docking:
            distance = -.83 if phase in ("withdraw", "disk_held") else -.503
            offset = frame @ np.array([.177, distance, 0.])
            error = orientation.T @ (disk + offset - origin)
            heading = orientation.T @ (frame @ np.array([-.26, .966, 0.]))
            yaw_error = np.arctan2(heading[1], heading[0])
            base = np.r_[bound(1.65 * error[:2], .25), np.clip(2.5 * yaw_error, -.60, .60)]
            if self.stationary_withdrawal and phase == "withdraw":
                base[:2] = bound(base[:2], .12)
                base[2] = 0.

        pose = {"dock_for_disk": "clear", "close_disk": "grasp", "disk_held": "withdraw",
                "stationary_withdraw": "lift_disk",
                "grasp_failed": "above"}.get(phase, phase)
        offset, quaternion = self.poses[pose]
        if (self.guarded_withdrawal or self.stationary_withdrawal) and phase in ("withdraw", "disk_held"):
            # Keep the loaded wrist at its lift angle until it clears the lid.
            quaternion = self.poses["lift_disk"][1]
        retry_offset = np.array([0., 0., 0.])
        if pose in ("align_disk", "grasp", "test_lift", "lift_disk"):
            if self.guarded_withdrawal:
                # Search above and below the nominal tab height. Repeatedly
                # lowering can drive the fingers into the wafer face.
                retry_offset[2] = (0., .012, -.012)[self.grasp_attempt]
            else:
                retry_offset[2] = -.012 * self.grasp_attempt
        right_target = disk + frame @ (np.array(offset) + retry_offset)
        if pose != "clear":
            right_target += self.grasp_correction
        left_target, left_rotation = self.left_support
        support_steps = 55 if self.stationary_withdrawal else 35 if self.guarded_withdrawal else 0
        if phase == "disk_held" or (phase == "withdraw" and self.phase_age >= support_steps):
            left_target = origin + orientation @ STOWED_WRISTS[0]
        if phase == "stationary_withdraw":
            right_target = self.withdraw_position
        targets = (np.stack([left_target, right_target]) - origin) @ orientation
        rotations = [orientation.T @ left_rotation,
                     orientation.T @ frame @ Rotation.from_quat(quaternion).as_matrix()]
        if phase == "stationary_withdraw":
            rotations[1] = orientation.T @ self.withdraw_rotation
        error_right = np.linalg.norm(targets[1] - wrists[1])
        if self.stationary_withdrawal and phase in (
            "close_disk", "test_lift", "lift_disk", "stationary_withdraw", "withdraw", "disk_held"
        ) and self.phase_age % 5 == 0:
            rgb = obs["right_hand_camera_rgb"]
            tab = tab_edge_x(rgb)
            grip = obs["gripper_pos"][1]
            correlation = None
            if self.tab_template is not None:
                roi = cv2.cvtColor(rgb[82:155, 66:158], cv2.COLOR_RGB2GRAY)
                correlation = float(cv2.matchTemplate(roi, self.tab_template, cv2.TM_CCOEFF_NORMED).max())
                self.grip_votes.append(1.1 <= grip < 1.68 and correlation >= .65)
            print(f"grip trace step={self.ticks} phase={phase} finger_rad={grip:.3f} "
                  f"tab_x={tab} correlation={correlation}", flush=True)
        if phase == "grasp" and self.phase_age >= 24 and error_right < .045 and self.phase_age % 8 == 0:
            tab_x = tab_edge_x(obs["right_hand_camera_rgb"])
            if tab_x is not None:
                self.last_tab_error = tab_x - self.tab_target_x
                if abs(self.last_tab_error) > self.tab_tolerance:
                    wrist = Rotation.from_quat(obs["eef_quat"][1]).as_matrix() @ np.diag([1., -1., -1.])
                    direction = unit_xy(wrist @ RIGHT_CAMERA_ROTATION[:, 0])
                    correction = direction * np.clip(self.tab_gain * self.last_tab_error,
                                                     -self.tab_limit, self.tab_limit)
                    self.grasp_correction = bound(self.grasp_correction + correction, .052)
        if phase == "clear" and (error_right < .035 or self.phase_age >= 90):
            self.change("dock_for_disk")
        elif phase == "dock_for_disk" and (np.linalg.norm(error[:2]) < .025 and abs(yaw_error) < .07
                                         or self.phase_age >= 180):
            self.disk = disk.copy()
            self.change("above")
        elif phase == "above" and (error_right < .04 or self.phase_age >= 85):
            self.change("align_disk")
        elif phase == "align_disk" and (error_right < .04 or self.phase_age >= 75):
            self.last_tab_error = None
            self.change("grasp")
        elif phase == "grasp" and (
            self.phase_age >= self.grasp_timeout or error_right < .045 and (
                self.phase_age >= 32 and self.last_tab_error is not None
                and abs(self.last_tab_error) <= self.tab_tolerance
                or self.phase_age >= 64 and self.last_tab_error is None
            )
        ):
            self.change("close_disk")
        elif phase == "close_disk" and self.phase_age >= 26:
            grip_position = obs["gripper_pos"][1]
            print(f"wafer grasp {self.grasp_attempt + 1}: right gripper {grip_position:.3f} rad, "
                  f"tab error {self.last_tab_error}", flush=True)
            if 1.1 <= grip_position <= 1.68:
                self.last_grasp_position = grip_position
                self.test_grip_samples.clear()
                self.change("test_lift")
            elif self.grasp_attempt < 2:
                self.grasp_attempt += 1
                self.change("align_disk")
            else:
                self.change("grasp_failed")
        elif phase == "test_lift":
            grip_position = obs["gripper_pos"][1]
            self.test_grip_samples.append(grip_position)
            if self.phase_age >= (48 if self.guarded_withdrawal else 30):
                print(f"wafer test lift: right gripper {grip_position:.3f} rad", flush=True)
                settled = (max(self.test_grip_samples) < 1.68
                           and np.ptp(self.test_grip_samples) < .035)
                if grip_position < 1.69 and (settled if self.guarded_withdrawal
                                             else grip_position < self.last_grasp_position + .14):
                    self.change("lift_disk")
                elif self.grasp_attempt < 2:
                    self.grasp_attempt += 1
                    self.change("align_disk")
                else:
                    self.change("grasp_failed")
        elif phase == "lift_disk" and self.phase_age >= 44:
            if self.stationary_withdrawal:
                rgb = obs["right_hand_camera_rgb"]
                tab = tab_edge_x(rgb)
                center = int(np.clip(tab if tab is not None else 112, 82, 142))
                template = cv2.cvtColor(rgb[101:141, center-12:center+12], cv2.COLOR_RGB2GRAY)
                self.tab_template = template if template.std() >= 8 else None
                self.withdraw_position = origin + orientation @ wrists[1] - .22 * self.forward
                self.withdraw_rotation = orientation @ self.commanded_rotations[1]
                self.change("stationary_withdraw")
            else:
                self.change("withdraw")
        elif phase == "stationary_withdraw":
            if error_right < .035 and len(self.grip_votes) == 5 and sum(self.grip_votes) >= 4:
                self.change("withdraw")
            elif self.phase_age >= 130:
                self.change("grasp_failed")
        elif phase == "withdraw" and self.phase_age >= (150 if self.stationary_withdrawal else 108):
            verified = len(self.grip_votes) == 5 and sum(self.grip_votes) >= 4
            self.change("disk_held" if not self.stationary_withdrawal or verified else "grasp_failed")

        closed = phase in ("close_disk", "test_lift", "lift_disk", "stationary_withdraw", "withdraw", "disk_held")
        return targets, rotations, base, (1, -1 if closed else 1)


class Packer(PackingMotion, Extractor):
    pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-steps", type=int, help="Stop after this many accepted actions for a local run")
    parser.add_argument("--robust-align", action="store_true",
                        help="Use bounded visual reacquisition and centered pose refinement")
    parser.add_argument("--extract", action="store_true", help="Continue from the lid hold to disk extraction")
    parser.add_argument("--pack", action="store_true", help="Continue from extraction to box placement")
    parser.add_argument("--stationary-withdrawal", action="store_true",
                        help="Verify the grip after retracting the wrist with the base stopped")
    parser.add_argument("--placement", choices=("direct", "waypoint", "low-drop"), default="direct",
                        help="Choose the transport path and release height")
    parser.add_argument("--precision-grasp", action="store_true",
                        help="Use the tighter wrist-camera alignment calibrated from Run 84")
    parser.add_argument("--preview", metavar="TITLE", help="Show live camera feeds on the current X11 display")
    args = parser.parse_args()
    policy_type = Packer if args.pack else Extractor if args.extract else Opener
    if args.stationary_withdrawal:
        if not (args.extract or args.pack):
            parser.error("--stationary-withdrawal requires --extract or --pack")
        policy_type.stationary_withdrawal = True
    if args.pack:
        Packer.placement = args.placement
        Packer.guarded_withdrawal = args.placement != "direct"
    if args.precision_grasp:
        if not (args.extract or args.pack):
            parser.error("--precision-grasp requires --extract or --pack")
        policy_type.tab_target_x = 86
        policy_type.tab_tolerance = 7
        policy_type.tab_gain = .00075
        policy_type.tab_limit = .012
        policy_type.grasp_timeout = 125
    if args.preview and "ECM_PREVIEW_DISPLAY" in os.environ:
        os.environ["DISPLAY"] = os.environ["ECM_PREVIEW_DISPLAY"]
        os.environ["XAUTHORITY"] = os.environ["ECM_PREVIEW_XAUTHORITY"]
    endpoint = os.environ["ECM27_EVAL_ENDPOINT"]
    cv2.setNumThreads(1)
    with grpc.insecure_channel(endpoint, options=[("grpc.max_receive_message_length", 64 * 1024 * 1024)]) as channel:
        grpc.channel_ready_future(channel).result(timeout=1200)
        client = PolicyClient(channel)
        observation = client.get_observation(pb.Empty(), timeout=30)
        policies = [policy_type(args.robust_align) for _ in observation.observations]
        steps = count() if args.max_steps is None else range(args.max_steps)
        for step in steps:
            actions = [None] * len(policies)
            while True:
                for i, (obs, terminated, truncated) in enumerate(
                    zip(observation.observations, observation.terminated, observation.truncated)
                ):
                    if terminated or truncated:
                        policies[i] = policy_type(args.robust_align)
                        actions[i] = None
                    if actions[i] is None:
                        frame = decode(obs)
                        actions[i] = pb.Action(values=policies[i].step(frame))
                        if args.preview and i == 0:
                            wrists = np.vstack([
                                cv2.resize(frame[name], (240, 240))
                                for name in ("left_hand_camera_rgb", "right_hand_camera_rgb")
                            ])
                            preview = np.hstack((frame["first_person_camera_rgb"], wrists))
                            preview = cv2.cvtColor(preview, cv2.COLOR_RGB2BGR)
                            cv2.putText(preview, f"Step {step + 1}  {policies[i].phase}", (12, 28),
                                        cv2.FONT_HERSHEY_SIMPLEX, .65, (30, 230, 255), 2)
                            cv2.imshow(args.preview, preview)
                            cv2.waitKey(1)
                try:
                    observation = client.step(pb.ActionBatch(actions=actions), timeout=120)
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
            if not (args.extract or args.pack) and args.max_steps is not None and all(
                policy.phase == "hold" and policy.phase_age >= 70 for policy in policies
            ):
                break
            if (args.extract or args.pack) and args.max_steps is not None and all(
                policy.phase in {"grasp_failed", "packing_failed"}
                or args.pack and policy.phase == "packing_done" and policy.phase_age >= 45
                or not args.pack and policy.phase == "disk_held" and policy.phase_age >= 25
                for policy in policies
            ):
                break

        if args.extract and not args.pack and args.max_steps is not None:
            for policy, observation_frame in zip(policies, observation.observations, strict=True):
                grip = float(decode(observation_frame)["gripper_pos"][1])
                print(f"Final extraction phase={policy.phase}, finger={grip:.3f} rad", flush=True)
                if policy.phase != "disk_held" or policy.phase_age < 25 or not 1.1 <= grip < 1.69:
                    raise SystemExit("Extraction did not finish with a settled grip.")


if __name__ == "__main__":
    main()
