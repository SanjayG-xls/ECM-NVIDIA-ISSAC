#!/usr/bin/env python3
"""Fetch checksum-pinned organizer assets into a local working directory."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(entry, target):
    expected_size, expected_hash = entry["bytes"], entry["sha256"]
    if target.is_file() and target.stat().st_size == expected_size and checksum(target) == expected_hash:
        print(f"Verified {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".{target.name}.{os.getpid()}.partial")
    try:
        with urllib.request.urlopen(entry["url"], timeout=90) as response, partial.open("xb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if partial.stat().st_size != expected_size or checksum(partial) != expected_hash:
            raise ValueError(f"Checksum or size mismatch for {entry['path']}")
        partial.replace(target)
        print(f"Downloaded and verified {target}")
    finally:
        partial.unlink(missing_ok=True)


def prepare_replay(archive, target, source_hash):
    import h5py

    if target.is_file():
        with h5py.File(target, "r") as existing:
            if existing.attrs.get("handoff_source_sha256") == source_hash and existing["data/demo_0/actions"].shape == (620, 20):
                print(f"Verified prepared replay {target}")
                return
        raise FileExistsError(f"Existing replay source has different provenance: {target}")
    partial = target.with_name(f".{target.name}.{os.getpid()}.partial")
    try:
        with tarfile.open(archive) as tar:
            member, = (m for m in tar.getmembers() if m.isfile() and m.name.endswith("/galbot_success.hdf5"))
            stream = tar.extractfile(member)
            with stream, h5py.File(io.BytesIO(stream.read()), "r") as original, h5py.File(partial, "x") as output:
                source = original["data/demo_0"]
                if len(source["actions"]) < 620 or source["actions"].shape[1:] != (20,):
                    raise ValueError("Unexpected organizer action shape")
                output.attrs.update(original.attrs)
                output.attrs["handoff_source_sha256"] = source_hash
                data = output.create_group("data")
                data.attrs.update(original["data"].attrs)
                data.attrs["total"] = 620
                demo = data.create_group("demo_0")
                demo.attrs.update(source.attrs)
                if "success" in demo.attrs:
                    del demo.attrs["success"]
                demo.attrs["num_samples"] = 620

                def copy(name, node):
                    if isinstance(node, h5py.Group):
                        demo.require_group(name).attrs.update(node.attrs)
                        return
                    crop = node.ndim and not name.startswith("initial_state/")
                    demo.create_dataset(name, data=node[:620] if crop else node[()]).attrs.update(node.attrs)

                source.visititems(copy)
        partial.replace(target)
        print(f"Prepared 620-step action replay at {target}")
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", action="append", choices=("40000", "45000", "50000"))
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--work-dir", type=Path, default=Path(os.environ.get("ECM_WORK_DIR", ROOT / ".ecm-local")))
    args = parser.parse_args()
    if not args.checkpoint and not args.demo:
        parser.error("choose --demo, --checkpoint, or both")
    work = args.work_dir.resolve()
    if args.checkpoint:
        manifest = json.loads((ROOT / "4/sources.json").read_text())
        for checkpoint in set(args.checkpoint):
            for entry in manifest:
                if entry["path"].startswith(f"checkpoint-{checkpoint}/"):
                    fetch(entry, work / "models" / entry["path"])
    if args.demo:
        entry = json.loads((ROOT / "3/source.json").read_text())
        archive = work / "demo" / Path(entry["path"]).name
        fetch(entry, archive)
        prepare_replay(archive, archive.with_name("open_chamber.hdf5"), entry["sha256"])


if __name__ == "__main__":
    main()
