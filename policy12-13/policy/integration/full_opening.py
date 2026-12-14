"""Construct the established opening, extraction and packing policy."""
from types import SimpleNamespace

import numpy as np
from examples.policy_docker.chamber_open_bimanual import Extractor, Opener, ParkedExtractor, robot_frames
from stage6.vision import lid_angle as fit_lid_outline

def build_opening():
    args = SimpleNamespace(park_lid=True, extract=True, pack=True, lid_release="organizer-contact", run84_extraction=False)
    policy_type = ParkedExtractor if args.park_lid else Extractor if args.extract else Opener
    if args.park_lid and (args.pack or args.lid_release != "vertical"):
        class ConfiguredExtractor(ParkedExtractor):
            parked_angle_minimum = 76
            release_style = args.lid_release
            run84_extraction = args.run84_extraction

            parked_outline = None

            def lid_angle(self, obs, orientation, origin, hinge, frame):
                contrast = super().lid_angle(obs, orientation, origin, hinge, frame)
                if self.phase != "verify_parked_lid" and not self.lid_parked:
                    return contrast
                camera, _, _, _ = robot_frames(obs)
                camera[:3, :3] = orientation @ camera[:3, :3]
                camera[:3, 3] = origin + orientation @ camera[:3, 3]
                if self.phase == "verify_parked_lid":
                    outline = fit_lid_outline(obs, camera, require_two_edges=True)
                    estimate = contrast
                    if (contrast is None or contrast < self.parked_angle_minimum) and outline is not None:
                        estimate = float(np.rad2deg(outline))
                    if estimate is not None and estimate >= self.parked_angle_minimum:
                        self.parked_outline = float(np.deg2rad(estimate))
                    print(f"Parking RGB: step={self.ticks} contrast={contrast} outline_rad={outline}", flush=True)
                    return estimate

                tracked = fit_lid_outline(
                    obs, camera, self.parked_outline, window=(.12, .06), require_two_edges=True
                )
                if tracked is not None and np.rad2deg(tracked) >= self.parked_angle_minimum:
                    self.parked_outline = tracked
                    return float(np.rad2deg(tracked))

                # The verified lid can leave the frame as the robot approaches
                # the wafer. Count a falling view only when both fits see it.
                broad = fit_lid_outline(obs, camera, require_two_edges=True)
                if broad is not None and contrast is not None:
                    broad_degrees = float(np.rad2deg(broad))
                    if max(contrast, broad_degrees) < self.parked_angle_minimum and abs(contrast - broad_degrees) <= 8:
                        print(f"Falling lid RGB: step={self.ticks} contrast={contrast} outline={broad_degrees:.1f}",
                              flush=True)
                        return max(contrast, broad_degrees)
                return None

            if release_style == "organizer-contact" and not run84_extraction:
                tab_center = 86
                tab_tolerance = 7
                tab_samples_required = 1
                align_tab_angle = False
                retry_heights = (0., .012, -.012)
                # Tool poses measured during the organizer's approach and lift,
                # relative to the wafer center and expressed in chamber axes.
                if args.pack:
                    poses = {
                        **Extractor.poses,
                        "align_disk": ((.199, -.011, .348), (.890, .095, .432, -.106)),
                        "grasp": ((.177, -.014, .234), (.934, -.041, .356, .014)),
                        "test_lift": ((.197, -.037, .307), (.963, -.088, .255, .023)),
                        "lift_disk": ((.222, -.056, .392), (.976, -.127, .176, .007)),
                    }

        policy_type = ConfiguredExtractor
        if args.pack:
            from examples.policy_docker.packing_motion import PackingMotion

            class ParkedPacker(PackingMotion, ConfiguredExtractor):
                packing_left_stow = ParkedExtractor.left_stow

            policy_type = ParkedPacker
    return policy_type(True)
