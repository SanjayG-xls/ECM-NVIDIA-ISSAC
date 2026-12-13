"""Construct the established opening, extraction and packing policy."""
from types import SimpleNamespace
from examples.policy_docker.chamber_open_bimanual import Opener, Extractor, ParkedExtractor

def build_opening():
    args = SimpleNamespace(park_lid=True, extract=True, pack=True, lid_release="organizer-contact", run84_extraction=False)
    policy_type = ParkedExtractor if args.park_lid else Extractor if args.extract else Opener
    if args.park_lid and (args.pack or args.lid_release != "vertical"):
        class ConfiguredExtractor(ParkedExtractor):
            parked_angle_minimum = 76
            release_style = args.lid_release
            run84_extraction = args.run84_extraction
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
