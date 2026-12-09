"""Crop corrected organizer HDF5 demonstrations to completed opening segments."""

import argparse
import io
from pathlib import Path
import tarfile

import h5py
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    with h5py.File(args.output, "x") as output:
        data = output.create_group("data")
        for number, archive_path in enumerate(sorted(args.archives)):
            with tarfile.open(archive_path) as archive:
                member, = (m for m in archive.getmembers()
                           if m.isfile() and m.name.endswith("/galbot_success.hdf5"))
                with h5py.File(io.BytesIO(archive.extractfile(member).read())) as source:
                    episode, = source["data"].values()
                    if not episode.attrs.get("success"):
                        raise ValueError(f"Expected a successful demonstration in {archive_path.name}")
                    angle = np.abs(episode["states/articulation/Chamber001_01/joint_position"][:, 0])
                    rate = np.r_[np.inf, np.abs(np.diff(angle)) * 50]
                    stable = (angle >= 0.4 * np.pi / 2) & (rate <= 0.1)
                    windows = np.convolve(stable, np.ones(50, dtype=int), mode="valid")
                    qualifying = np.flatnonzero(windows == 50)
                    if not len(qualifying):
                        raise ValueError(f"No stable opening in {archive_path.name}")
                    end = min(qualifying[0] + 75, len(angle))
                    if not number:
                        output.attrs.update(source.attrs)
                        data.attrs.update(source["data"].attrs)
                    clip = data.create_group(f"demo_{number}")
                    clip.attrs.update(episode.attrs)
                    clip.attrs["num_samples"] = end
                    clip.attrs["source_archive"] = archive_path.name

                    def copy_dataset(name, node):
                        if isinstance(node, h5py.Group):
                            clip.require_group(name)
                        else:
                            crop = node.ndim and not name.startswith("initial_state/")
                            clip.create_dataset(name, data=node[:end] if crop else node[()])

                    episode.visititems(copy_dataset)
                    print(f"{clip.name}: {archive_path.name}, {end} frames")
        data.attrs["total"] = sum(group.attrs["num_samples"] for group in data.values())


if __name__ == "__main__":
    main()
