"""Shared closed-loop transport and tray placement."""

import numpy as np
from scipy.spatial.transform import Rotation


def bound(vector, limit):
    length = np.linalg.norm(vector)
    return vector * min(1., limit / length) if length else vector


class PackingMotion:
    """Continue extraction with a closed-loop carry and placement."""

    # Dock and wrist targets calibrated from the organizer demonstration.
    # The public end-effector pose and forward kinematics locate the robot.
    dock = np.array([.34, -.99])
    heading = np.array([.33, .944, 0.])
    above_box = np.array([.739, -.595, 1.43])
    in_box = np.array([.739, -.595, 1.043])
    place_rotation = (Rotation.from_quat([-.2588, -.2929, -.5732, .7202]).as_matrix()
                      @ np.diag([1., -1., -1.]))
    placement = "direct"
    packing_left_stow = np.array([.15, .29, 1.12])

    def wrist_speed(self, arm):
        if arm == 1 and self.phase == "lower_into_box":
            return .14
        return super().wrist_speed(arm)

    def manipulate(self, obs, orientation, origin, wrists):
        if self.phase == "disk_held" and self.phase_age >= 25:
            self.carry_position = wrists[1].copy()
            self.carry_rotation = self.commanded_rotations[1].copy()
            self.change("lift_for_tray")
        if self.phase not in {"lift_for_tray", "clear_table", "carry_to_box", "above_box", "lower_into_box", "release_in_box",
                              "packing_done", "packing_failed"}:
            return super().manipulate(obs, orientation, origin, wrists)

        phase = self.phase
        base = np.zeros(3)
        target = self.carry_position
        rotation = self.carry_rotation
        if phase in {"lift_for_tray", "clear_table", "carry_to_box"}:
            position = origin + orientation @ target
            position[2] = max(position[2], self.above_box[2])
            target = orientation.T @ (position - origin)
        wrist_world = origin + orientation @ wrists[1]
        wrist_height = wrist_world[2]
        actual_rotation = (orientation.T @ Rotation.from_quat(obs["eef_quat"][1]).as_matrix()
                           @ np.diag([1., -1., -1.]))
        place_rotation = orientation.T @ self.place_rotation
        angle_error = Rotation.from_matrix(actual_rotation.T @ place_rotation).magnitude()
        release_height = .055 if self.placement == "low-drop" else .05
        bottom = self.in_box + [0., 0., release_height]
        released = phase in {"release_in_box", "packing_done"}
        if not released and obs["gripper_pos"][1] >= 1.69:
            print(f"packing grip check: right gripper {obs['gripper_pos'][1]:.3f} rad", flush=True)
            release_offset = wrist_world - self.in_box
            if (phase == "lower_into_box" and np.linalg.norm(release_offset[:2]) < .035
                    and -.02 <= release_offset[2] <= .14 and angle_error < .20):
                self.release_position = wrist_world.copy()
                print(f"Packing recovery: settling above tray at {wrist_world.round(3).tolist()}", flush=True)
                self.change("release_in_box")
                target = wrists[1].copy()
                rotation = actual_rotation
                released = True
            else:
                self.change("packing_failed")
        elif phase == "lift_for_tray":
            if wrist_height >= self.above_box[2] - .015 and self.phase_age >= 20:
                self.change("clear_table" if self.placement != "direct" else "carry_to_box")
        elif phase in {"clear_table", "carry_to_box"} and wrist_height >= self.above_box[2] - .025:
            waypoint = np.array([self.dock[0], -1.16]) if phase == "clear_table" else self.dock
            error = orientation.T @ np.r_[waypoint - origin[:2], 0.]
            local_heading = orientation.T @ self.heading
            yaw = np.arctan2(local_heading[1], local_heading[0])
            base = np.r_[bound(1.3 * error[:2], .24), np.clip(2. * yaw, -.5, .5)]
            if phase == "clear_table":
                base[2] = 0.
                if np.linalg.norm(error[:2]) < .04:
                    self.change("carry_to_box")
            elif np.linalg.norm(error[:2]) < .025 and abs(yaw) < .07:
                self.change("above_box")
        elif phase in {"above_box", "lower_into_box", "release_in_box", "packing_done"}:
            position = self.above_box
            if phase == "lower_into_box":
                position = bottom
            elif phase == "release_in_box":
                position = self.release_position
            target = orientation.T @ (position - origin)
            rotation = place_rotation
            reached = np.linalg.norm(target - wrists[1]) < .025 and angle_error < .15
            if phase == "above_box" and reached and self.phase_age >= 20:
                self.change("lower_into_box")
            elif phase == "lower_into_box" and reached and self.phase_age >= 30:
                self.release_position = bottom.copy()
                self.change("release_in_box")
            elif phase == "release_in_box" and self.phase_age >= 70 and obs["gripper_pos"][1] < .25:
                self.change("packing_done")
        if phase != "packing_done" and self.phase_age > 300:
            self.change("packing_failed")
        return (np.stack([self.packing_left_stow, target]),
                [self.commanded_rotations[0], rotation], base, (1, 1 if released else -1))
