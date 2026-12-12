"""Compare Task 5 descents after identical organizer prerequisite and grasp actions."""
import argparse
from pathlib import Path
import h5py
import numpy as np
from scipy.spatial.transform import Rotation, Slerp

ROOT = Path(__file__).resolve().parents[1]

def descent(start, goal, count):
    fraction = np.linspace(0, 1, count + 1)[1:]
    smooth = fraction * fraction * (3 - 2 * fraction)
    rows = np.repeat(start[None], count, axis=0)
    rows[:, 7:10] = start[7:10] + smooth[:, None] * (goal[7:10] - start[7:10])
    rows[:, 10:14] = Slerp([0, 1], Rotation.from_quat([start[10:14], goal[10:14]]))(smooth).as_quat()
    rows[:, 16:] = 0
    rows[:, 15] = -1
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / '.ecm-local/demo/organizer-full-reference.hdf5')
    parser.add_argument('--prefix-shift', type=int, default=0, help='Extra prerequisite steps inserted before Task 5')
    parser.add_argument('--output-root', type=Path, default=ROOT / '.ecm-local/task5')
    args = parser.parse_args()
    shift = args.prefix_shift
    with h5py.File(args.source) as source:
        demo = source['data/demo_0']
        actions = demo['actions'][:]
        prefix = actions[:3551 + shift]
        goal = actions[3626 + shift].copy()
        for method, duration, hold in [('guided-descent', 100, 50), ('slow-seat', 250, 100)]:
            down = descent(prefix[-1], goal, duration)
            seated = np.repeat(down[-1][None], hold, axis=0)
            suffix = actions[3627 + shift:3800 + shift]
            trial = np.concatenate([prefix, down, seated, suffix])
            directory = args.output_root / method
            directory.mkdir(parents=True, exist_ok=True)
            with h5py.File(directory / 'actions.hdf5', 'x') as out:
                out.attrs.update(source.attrs)
                data = out.create_group('data')
                data.attrs.update(source['data'].attrs)
                data.attrs['total'] = len(trial)
                episode = data.create_group('demo_0')
                episode.attrs['num_samples'] = len(trial)
                demo.copy('initial_state', episode)
                episode.create_dataset('actions', data=trial)
            print(method, len(trial))

if __name__ == '__main__':
    main()
