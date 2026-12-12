"""Insert staged right-arm contact dwells into the unchanged demonstration actions."""
import argparse
from pathlib import Path
import h5py
import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
FRAMES = {1564: (0, -1), 1882: (1, 1), 1946: (0, 1), 2125: (1, -1)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offset-scale', type=float, default=0.0)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    diagnostics = ROOT / '.ecm-local/task5/reference/actions_action_replay_record.hdf5'
    with h5py.File(diagnostics) as live, h5py.File(ROOT / '.ecm-local/demo/organizer-full-reference.hdf5') as source:
        measured = live['data/demo_1']
        demo = source['data/demo_0']
        actions = demo['actions'][:]
        ref = np.median(measured['states/rigid_object/Chamber002/root_pose'][25:50, :3], axis=0)
        rows = []
        for frame, action in enumerate(actions):
            rows.append(action.copy())
            if frame not in FRAMES:
                continue
            axis, direction = FRAMES[frame]
            sponge = measured['states/rigid_object/spongebody/root_pose'][frame, :3]
            half = .344 if axis == 0 else .347
            distance = half - direction * (sponge[axis] - ref[axis])
            delta = np.zeros(3)
            delta[axis] = direction * max(0.0, distance - .04) * args.offset_scale
            robot = measured['states/articulation/robot/root_pose'][frame]
            root_delta = Rotation.from_quat(robot[3:]).inv().apply(delta)
            start = action.copy()
            start[16:] = 0
            # Retain the actual recorded wrist orientation and grasp command.
            for fraction in np.linspace(0, 1, 76)[1:]:
                value = start.copy()
                value[7:10] += root_delta * fraction
                rows.append(value)
            rows.extend([rows[-1].copy() for _ in range(100)])
            for fraction in np.linspace(1, 0, 76)[1:]:
                value = start.copy()
                value[7:10] += root_delta * fraction
                rows.append(value)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with h5py.File(args.output, 'x') as out:
            out.attrs.update(source.attrs)
            data = out.create_group('data')
            data.attrs.update(source['data'].attrs)
            data.attrs['total'] = len(rows)
            episode = data.create_group('demo_0')
            episode.attrs['num_samples'] = len(rows)
            demo.copy('initial_state', episode)
            episode.create_dataset('actions', data=np.asarray(rows))
        print(args.output, len(rows), 'offset scale', args.offset_scale)

if __name__ == '__main__':
    main()
