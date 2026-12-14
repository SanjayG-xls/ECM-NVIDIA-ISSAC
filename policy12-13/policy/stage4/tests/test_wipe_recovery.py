import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from stage4.controller import ChamberCleaner, State


class WipeRecoveryTests(unittest.TestCase):
    def setup_wipe(self, travel, clear):
        controller = ChamberCleaner()
        controller.state = State.WIPE_X_NEG
        controller.phase = 1
        controller.age = 150
        controller.grasp = np.eye(4)
        controller.chamber = controller.chamber_inv = np.eye(4)
        contact = np.eye(4)
        endpoint = contact.copy()
        endpoint[1, 3] = .06
        controller.plan = SimpleNamespace(face="x_neg", contact=contact, stroke_end=endpoint)
        controller.stroke_ticks = 8
        controller.stroke_origin = contact[:3, 3].copy()
        controller.stroke_progress = travel
        controller.stroke_progress_age = 40
        controller.stroke_contact_ticks = controller.stroke_contact_peak = 50
        controller.geometry = Mock()
        controller.geometry.contact_proxy.return_value = True
        controller.geometry.clear_segment.return_value = clear
        right = np.eye(4)
        right[1, 3] = travel
        return controller, right

    def test_stalled_wipe_with_contact_withdraws_from_measured_pose(self):
        controller, right = self.setup_wipe(.023, True)
        with patch.object(controller, "arrived", return_value=False):
            controller.wipe(right)
        self.assertEqual(controller.phase, 2)
        np.testing.assert_allclose(controller.stroke_retract[:3, 3], [.065, .023, 0.])
        controller.geometry.clear_segment.assert_called_once()

    def test_insufficient_travel_or_blocked_retreat_keeps_stroke_active(self):
        for travel, clear in ((.005, True), (.023, False)):
            with self.subTest(travel=travel, clear=clear):
                controller, right = self.setup_wipe(travel, clear)
                with patch.object(controller, "arrived", return_value=False):
                    controller.wipe(right)
                self.assertEqual(controller.phase, 1)


class FinalWallStationTests(unittest.TestCase):
    def test_dock_preserves_base_clearance_and_wipe_reach(self):
        from integration.motion import joints_and_links
        from stage4.math3d import inverse, pose
        from stage4.planner import Geometry, LAYOUT_ORIGIN, tabletop_grasp
        from stage4.transit import LINK_CORNERS, RIGHT_CARRY, Transit

        geometry = Geometry(-np.pi / 2)
        sponge, pickup_wrist = tabletop_grasp([.375, -.547, .765], .24)
        grasp = inverse(pickup_wrist) @ sponge
        plan = geometry.plan("y_pos", grasp)
        chamber = pose(LAYOUT_ORIGIN, [0., 0., 0., 1.])
        dock = chamber @ plan.station
        base = [("base_link", cloud) for cloud in LINK_CORNERS["base_link"]]
        self.assertIsNone(Transit(geometry).collision(dock, base, margin=.045))

        obs = {"joint_pos": np.zeros(77)}
        right_joints = [51, 54, 56, 58, 60, 62, 64]
        targets = [dock @ RIGHT_CARRY, *(chamber @ target @ inverse(grasp) for target in (
            plan.above, plan.precontact, plan.contact, plan.stroke_end, plan.retract,
        ))]
        for target in targets:
            goal = inverse(dock) @ target
            joints, links = joints_and_links(obs, 1, goal, iterations=110)
            obs["joint_pos"][right_joints] = joints
            self.assertLess(np.linalg.norm(goal[:3, 3] - links[-1][:3, 3]), .015)
