import unittest

import cv2
import numpy as np

from examples.policy_docker.chamber_open_bimanual import HEAD, HEAD_MOUNT, LEGS, chain
from integration.motion import station
from stage5.vision import project
from stage6.vision import LENGTH, LID_TOP, WIDTH, lid_angle, lid_transform


class ParkingOutlineTests(unittest.TestCase):
    def setUp(self):
        joints = np.zeros(77)
        self.camera = station(-.45, -1.095, np.pi / 2) @ chain(
            joints, HEAD, "head", chain(joints, LEGS, "leg")
        ) @ HEAD_MOUNT

    def image(self, angle, background, foreground):
        corners = [
            [-WIDTH, 0., LID_TOP], [-WIDTH, -LENGTH, LID_TOP],
            [WIDTH, -LENGTH, LID_TOP], [WIDTH, 0., LID_TOP],
        ]
        uv, _ = project(self.camera, lid_transform(angle, corners))
        rgb = np.full((480, 640, 3), background, dtype=np.uint8)
        cv2.polylines(rgb, [uv.round().astype(np.int32)], False, (foreground,) * 3, 2)
        return {"first_person_camera_rgb": rgb}

    def test_fit_distinguishes_upright_from_partial_open_under_reversed_contrast(self):
        for degrees in (62, 88):
            for colors in ((20, 210), (210, 20)):
                with self.subTest(degrees=degrees, colors=colors):
                    expected = np.deg2rad(degrees)
                    estimate = lid_angle(self.image(expected, *colors), self.camera, require_two_edges=True)
                    self.assertIsNotNone(estimate)
                    self.assertAlmostEqual(estimate, expected, delta=np.deg2rad(5))

    def test_blank_frame_does_not_verify_parking(self):
        estimate = lid_angle(self.image(np.pi / 2, 170, 170), self.camera, require_two_edges=True)
        self.assertIsNone(estimate)


class MovingParkingGuardTests(unittest.TestCase):
    def setUp(self):
        from integration.full_opening import build_opening

        self.policy = build_opening()
        self.policy.phase = "dock_for_disk"
        self.policy.lid_parked = True
        self.policy.parked_outline = float(np.deg2rad(88.))

    def estimate(self, contrast, fits):
        from unittest.mock import patch

        with (
            patch("integration.full_opening.ParkedExtractor.lid_angle", return_value=contrast),
            patch("integration.full_opening.robot_frames", return_value=(np.eye(4), None, None, None)),
            patch("integration.full_opening.fit_lid_outline", side_effect=fits),
        ):
            return self.policy.lid_angle({}, np.eye(3), np.zeros(3), np.zeros(3), np.eye(3))

    def test_unconfirmed_jump_does_not_report_falling_lid(self):
        self.assertIsNone(self.estimate(74., [None, np.deg2rad(32.)]))

    def test_agreeing_falling_views_reach_the_guard(self):
        self.assertAlmostEqual(self.estimate(65., [None, np.deg2rad(62.)]), 65.)

    def test_tracked_upright_view_does_not_depend_on_contrast(self):
        self.assertAlmostEqual(self.estimate(72., [np.deg2rad(87.)]), 87.)

    def test_valid_stationary_contrast_survives_false_outline(self):
        self.policy.phase = "verify_parked_lid"
        self.policy.lid_parked = False
        self.assertAlmostEqual(self.estimate(90., [np.deg2rad(22.5)]), 90.)

    def test_stationary_outline_can_recover_failed_contrast_fit(self):
        self.policy.phase = "verify_parked_lid"
        self.policy.lid_parked = False
        self.assertAlmostEqual(self.estimate(72., [np.deg2rad(87.)]), 87.)
