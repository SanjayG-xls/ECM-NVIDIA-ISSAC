#!/usr/bin/env python3
"""Prepare staged release trials after the organizer's approach to the tray."""

import argparse
from pathlib import Path

import h5py
import numpy as np
from scipy.spatial.transform import Rotation, Slerp


def interpolate(start, end, steps):
    time = np.linspace(0, 1, steps + 1)[1:]
    blend = time**2 * (3 - 2 * time)
    result = np.repeat(start[None], steps, axis=0)
    result[:, 7:10] = start[7:10] + blend[:, None] * (end[7:10] - start[7:10])
    rotation = Slerp([0, 1], Rotation.from_quat([start[10:14], end[10:14]]))
    result[:, 10:14] = rotation(blend).as_quat()
    result[:, 16:] = 0
    return result


def placement(actions, height):
    # By step 900 the demonstrated base is docked and nearly stationary.
    prefix = actions[:901]
    start = prefix[-1].copy()
    goal = start.copy()
    goal[7:14] = actions[950, 7:14]
    goal[9] += height
    descend = interpolate(start, goal, 65)
    release = descend[-1].copy()
    release[15] = 1
    retreat = release.copy()
    retreat[9] += .20
    return np.concatenate((prefix, descend, np.repeat(release[None], 60, axis=0),
                           interpolate(release, retreat, 45)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Organizer action HDF5")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with h5py.File(args.source) as source:
        original = source["data/demo_0"]
        actions = original["actions"][:]
        if actions.ndim != 2 or actions.shape[0] < 951 or actions.shape[1] != 20:
            parser.error("Expected the organizer's 20-dimensional Chamber Service demonstration")
        for name, height in (("guided-descent", 0.), ("low-drop", .055)):
            trial = placement(actions, height)
            path = args.output / name / "actions.hdf5"
            path.parent.mkdir(parents=True, exist_ok=True)
            with h5py.File(path, "x") as output:
                output.attrs.update(source.attrs)
                data = output.create_group("data")
                data.attrs.update(source["data"].attrs)
                data.attrs["total"] = len(trial)
                episode = data.create_group("demo_0")
                episode.attrs["num_samples"] = len(trial)
                original.copy("initial_state", episode)
                episode.create_dataset("actions", data=trial)
            print(path)


if __name__ == "__main__":
    main()
