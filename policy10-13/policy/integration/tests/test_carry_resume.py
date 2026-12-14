from unittest import TestCase
from unittest.mock import patch

import numpy as np

from stage5.controller import WaferInstaller


class CarryResumeTest(TestCase):
    def test_one_checked_recovery_then_resume(self):
        policy = WaferInstaller()
        policy.phase = "carry"
        policy.pick = policy.grasp = np.eye(4)
        policy.held = True
        right = np.eye(4)
        command = np.zeros(19)
        with patch("stage5.controller.frames", return_value=(np.eye(4), [np.eye(4), right], np.eye(4))), \
             patch.object(policy.motion, "arms", return_value=command) as arms:
            policy.motion.blocked = ("left_hand", "wafer")
            policy.step({"gripper_pos": [0., 1.61]})
            self.assertEqual(policy.phase, "clear_idle_arm")
            self.assertIsNone(policy.failure)
            np.testing.assert_array_equal(policy.recovery_wrist, right)
            policy.motion.blocked = None
            with patch("stage5.controller.near", return_value=True):
                for _ in range(8):
                    policy.step({"gripper_pos": [0., 1.61]})
            self.assertEqual(policy.phase, "carry")
            self.assertIsNotNone(arms.call_args.kwargs["payload"])
            policy.motion.blocked = ("left_hand", "wafer")
            policy.step({"gripper_pos": [0., 1.61]})
            self.assertEqual(policy.phase, "hold")
