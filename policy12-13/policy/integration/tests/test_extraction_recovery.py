import unittest

import numpy as np

from examples.policy_docker.chamber_open_bimanual import Extractor


class ExtractionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.policy = Extractor()
        self.policy.front = np.zeros(3)
        self.policy.forward = np.array([0., 1., 0.])
        self.policy.disk = np.zeros(3)
        self.policy.left_support = (np.zeros(3), np.eye(3))
        self.wrists = np.zeros((2, 3))
        self.obs = {"gripper_pos": [0., 1.58]}
        self.origin = np.zeros(3)

    def step(self, phase, age, error):
        self.policy.phase = phase
        self.policy.phase_age = age
        pose = {"close_disk": "grasp"}.get(phase, phase)
        self.wrists[1] = np.array(self.policy.poses[pose][0]) + [error, 0., 0.]
        return self.policy.manipulate(self.obs, np.eye(3), self.origin, self.wrists)

    def test_timeout_with_observed_error_retracts_without_closing(self):
        _, _, _, grip = self.step("grasp", 95, .059)
        self.assertEqual(grip[1], 1)
        self.assertEqual(self.policy.phase, "reset_disk_wrist")
        self.assertEqual(self.policy.grasp_attempt, 1)

    def test_aligned_occluded_grasp_can_close_and_verify_lift(self):
        self.step("grasp", 65, .008)
        self.assertEqual(self.policy.phase, "close_disk")
        self.step("close_disk", 26, .008)
        self.assertEqual(self.policy.phase, "test_lift")
        self.step("test_lift", 30, .008)
        self.assertEqual(self.policy.phase, "lift_disk")

    def test_exhaustion_latches_failure(self):
        self.policy.grasp_attempt = 2
        _, _, _, grip = self.step("grasp", 95, .071)
        self.assertEqual(self.policy.phase, "grasp_failed")
        self.assertEqual(grip[1], 1)
