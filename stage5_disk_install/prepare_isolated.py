"""Prepare Task 5 alone using the organizer's pre-grasp physical state."""
from pathlib import Path
import h5py
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
output = ROOT / '.ecm-local/task5/isolated/actions.hdf5'
output.parent.mkdir(parents=True, exist_ok=True)
start, stop = 3217, 3800
with h5py.File(ROOT / '.ecm-local/demo/organizer-full-reference.hdf5') as source, h5py.File(output, 'x') as out:
    demo = source['data/demo_0']
    out.attrs.update(source.attrs)
    data = out.create_group('data')
    data.attrs.update(source['data'].attrs)
    actions = demo['actions'][start:stop]
    actions = np.concatenate((actions, np.repeat(actions[-1][None], 100, axis=0)))
    data.attrs['total'] = len(actions)
    episode = data.create_group('demo_0')
    episode.attrs['num_samples'] = len(actions)
    initial = episode.create_group('initial_state')
    def copy(name, node):
        if isinstance(node, h5py.Dataset):
            initial.create_dataset(name, data=node[start:start + 1])
    demo['states'].visititems(copy)
    episode.create_dataset('actions', data=actions)
print(output)
