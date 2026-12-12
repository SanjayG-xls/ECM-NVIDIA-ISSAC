"""Summarize measured organizer replacement motion for local diagnostics."""
import json
from pathlib import Path
import h5py
import numpy as np

root = Path(__file__).resolve().parents[1]
with h5py.File(root / '.ecm-local/demo/organizer-full-reference.hdf5') as source:
    demo = source['data/demo_0']
    replacement = demo['states/rigid_object/Chamber002_01/root_pose'][:]
    original = demo['states/rigid_object/Chamber002/root_pose'][:]
    actions = demo['actions'][:]
    moved = np.flatnonzero(np.linalg.norm(replacement[:, :3] - replacement[0, :3], axis=1) > .003)
    closed = np.flatnonzero(actions[:, 15] < 0)
    opened = np.flatnonzero((actions[1:, 15] >= 0) & (actions[:-1, 15] < 0)) + 1
    target = np.median(original[25:50, :3], axis=0)
    result = {
        'first_motion_frame': int(moved[0]),
        'right_gripper_release_frames': opened.tolist(),
        'target_from_original_rest_m': target.tolist(),
        'last_replacement_pose': replacement[-1].tolist(),
        'final_position_error_m': float(np.linalg.norm(replacement[-1, :3] - target)),
        'final_action': actions[-1].tolist(),
        'notes': 'Recorded demonstration diagnostics only. Live replay and policy results are separate.'
    }
    for i in range(3200, len(actions), 50):
        print(i, replacement[i, :3].round(4), actions[i, 15])
    (root / '.ecm-local/task5/reference/recorded_motion.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))
