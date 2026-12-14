import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from examples.policy_docker.packing_motion import PackingMotion


class PackingHarness(PackingMotion):
    def __init__(self, phase):
        self.phase = phase
        self.phase_age = 40
        self.carry_position = np.zeros(3)
        self.carry_rotation = np.eye(3)
        self.commanded_rotations = [np.eye(3), np.eye(3)]

    def change(self, phase):
        self.phase = phase
        self.phase_age = 0


class PackingRecoveryTests(unittest.TestCase):
    def step(self, controller, position, gripper):
        tool_rotation = controller.place_rotation @ np.diag([1., -1., -1.])
        quat = Rotation.from_matrix(tool_rotation).as_quat()
        obs = {"eef_quat": [quat, quat], "gripper_pos": [0., gripper]}
        return controller.manipulate(obs, np.eye(3), np.zeros(3), np.stack([np.zeros(3), position]))

    def test_late_slip_over_tray_opens_at_measured_position(self):
        controller = PackingHarness("lower_into_box")
        position = controller.in_box + [0., 0., .11]
        target, _, base, grip = self.step(controller, position, 1.703)
        self.assertEqual(controller.phase, "release_in_box")
        self.assertEqual(grip[1], 1)
        np.testing.assert_allclose(target[1], position)
        np.testing.assert_array_equal(base, np.zeros(3))
        target, _, _, grip = self.step(controller, position, 1.703)
        np.testing.assert_allclose(target[1], position)
        self.assertEqual(grip[1], 1)

    def test_slip_away_from_tray_keeps_failure_hold(self):
        for phase, offset in (("carry_to_box", [0., 0., .11]), ("lower_into_box", [.05, 0., .11])):
            with self.subTest(phase=phase, offset=offset):
                controller = PackingHarness(phase)
                _, _, _, grip = self.step(controller, controller.in_box + offset, 1.703)
                self.assertEqual(controller.phase, "packing_failed")
                self.assertEqual(grip[1], -1)

    def test_normal_approach_sets_raised_release_position(self):
        controller = PackingHarness("lower_into_box")
        position = controller.in_box + [0., 0., .05]
        self.step(controller, position, 1.5)
        self.assertEqual(controller.phase, "release_in_box")
        np.testing.assert_allclose(controller.release_position, position)
