# Task 2 wafer extraction

The [run index](index.csv) lists the recorded trials and their evaluator scores. Run 84 reproduced Run 31 on seed 42. The left wrist supported the lid at 59.3–59.6° during grasp and lift, and the right hand withdrew with the wafer. Isaac awarded 2/2 for opening and 1/1 for extraction.

From the repository root, run the saved Run 31 policy on a configured Isaac Sim host:

```bash
ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 ECM_LOCAL_LID_TRACE=1 \
  ECM_VISION_POLICY_DIR="$PWD/10-task2/run31-policy" \
  bash 1/run_ecm.sh vision --extract --robust-align --max-steps 1500
```

The organizer action replay scored all three points with the lid at 90° during extraction. This is a demonstration reference. The autonomous hands-free trials did not reproduce that result.

## Task 3 packing trial

The experimental packing policy starts with the same extraction controller. After a settled grasp, it carries the wafer to a dock calibrated from the organizer demonstration, lowers it into the box, opens the gripper, and retreats. It derives robot pose from the policy interface's joint and end-effector observations.

```bash
ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 ECM_POLICY_TIMEOUT=1800 \
  ECM_VISION_POLICY_DIR="$PWD/10-task2/run31-policy" \
  bash 1/run_ecm.sh vision --pack --robust-align --max-steps 2200
```

The launcher requires the bundled evaluator to award 2/2 for opening, 1/1 for extraction, and 1/1 for stable placement. The organizer's draft milestones use different scoring.

Add `--precision-grasp` to an extraction or packing trial to test the tighter wrist-camera alignment. The target comes from the successful grasp in Run 84. In Run 87, the original baseline opened the lid but missed the wafer tab.

On the RTX 4060 Ti, the best fresh autonomous trials scored 2/2 for opening and 1/1 for extraction. Both lost the wafer before placing it, leaving packing at 0/1. An action replay of the first 1,100 steps of the organizer demonstration scored 2/2, 1/1, and 1/1 on the same local evaluator. The replay is a reference for the packing motion.

Run 84 used `--extract`, so its episode ended with the wafer held in the right gripper. The `--pack` mode adds transport and release. `--placement waypoint` keeps the lift angle through withdrawal, holds the lid briefly as the right wrist clears it, and uses an aisle waypoint before docking. `--placement low-drop` uses that route with a release target 55 mm higher.

[NVIDIA's Isaac Sim pick-and-place tutorial](https://docs.isaacsim.omniverse.nvidia.com/6.0.1/robot_setup_tutorials/tutorial_pickplace_example.html) separates approach, descent, release, and retreat. [The staged trial generator](prepare_placement_trials.py) applies those phases to Galbot using a smooth Cartesian descent and quaternion interpolation. It keeps the organizer's approach through action 900 to control for grip and dock variations. The resulting scores measure placement given that approach.

Both staged releases earned 1/1 for packing on the local evaluator. The guided descent lowered the wafer to the organizer's release height. The low-drop trial opened the gripper from a target 55 mm higher. Both scored 2/2 for opening and 1/1 for extraction using the shared demonstration prefix.

To test Run 84's grasp with an initial 22 cm stationary-base withdrawal, add `--stationary-withdrawal` to the packing command and keep the default placement method. During the initial retraction the left wrist remains at the lid and the right wrist retains its lift angle. The policy requires four of the last five wrist-image and finger-angle checks to pass before driving the base and again before declaring the wafer held. The client log records the grip measurements by step.

The 14 cm trial with precision grasp held the wafer during stationary withdrawal and lost it between steps 973 and 978 after base retreat began at step 953. The evaluator awarded 2/2 for opening, 1/1 for extraction, and 0/1 for packing. The 22 cm follow-up missed the initial grasp, leaving the longer withdrawal unverified in a live rollout.

Packing now raises the right wrist to a 1.43 m world-height target before driving toward the tray. Base commands pause if measured wrist height drops more than 25 mm below that target. The wrist reaches the same XY position as the release target at the higher approach height before it starts a vertical descent.

On seed 42, the higher approach earned 2/2 for opening, 1/1 for extraction, and 1/1 for packing in autonomous run `vision-20261211T155323Z-LcZfHhrA`. With headless license acceptance set as documented in `ISAAC_SETUP.md`, the run command was:

```bash
env -u DISPLAY ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 ECM_POLICY_TIMEOUT=1800 \
  ECM_VISION_POLICY_DIR="$PWD/10-task2/run31-policy" \
  bash 1/run_ecm.sh vision --pack --precision-grasp --robust-align --max-steps 2200
```
