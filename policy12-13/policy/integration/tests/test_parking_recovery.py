from unittest import TestCase
from unittest.mock import Mock

from integration.full_opening import build_opening


class ParkingRecoveryTests(TestCase):
    def setUp(self):
        self.policy = build_opening()
        self.policy.phase = "verify_parked_lid"
        self.policy.lid_angle = Mock(return_value=None)

    def sample(self, age, angle=None, clear=True, settled=True):
        self.policy.phase_age = age
        self.policy.lid_angle.return_value = angle
        self.policy.verify_parking(None, None, None, None, None, clear, settled)

    def test_missing_view_reacquires_and_requires_six_fresh_samples(self):
        self.sample(96)
        self.assertEqual(self.policy.parking_view, 1)
        self.assertEqual(self.policy.phase, "verify_parked_lid")
        for age in range(8, 48, 8):
            self.sample(age, 88)
        self.assertFalse(self.policy.lid_parked)
        self.sample(48, 88)
        self.assertTrue(self.policy.lid_parked)
        self.assertEqual(self.policy.phase, "dock_for_disk")

    def test_unsettled_camera_does_not_verify(self):
        for age in range(8, 56, 8):
            self.sample(age, 88, settled=False)
        self.assertFalse(self.policy.lid_parked)
        self.policy.lid_angle.assert_not_called()

    def test_blocked_retreat_or_exhausted_view_holds(self):
        self.sample(96, clear=False)
        self.assertEqual(self.policy.phase, "park_failed")
        self.assertEqual(self.policy.parking_view, 0)
        self.policy.parking_view = 1
        self.sample(192)
        self.assertEqual(self.policy.phase, "park_failed")
