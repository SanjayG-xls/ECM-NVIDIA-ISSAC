"""Fit a regularized ACT action-head update using corrected organizer demonstrations."""

import argparse
import hashlib
import itertools
from pathlib import Path

import h5py
import numpy as np
import torch
from safetensors.torch import load_file, save_file

from examples.policy_docker.act_policy import CAMERAS, ChamberACT, make_batch


def episode_features(reference, render):
    obs = render["obs"]
    actions = np.asarray(reference["actions"], dtype=np.float32)
    if len(obs["joint_pos"]) != len(actions):
        raise ValueError(f"Replay lost frame alignment for {reference.name}")
    # Replay stores the image after the action. Pair it with the next action.
    indices = np.arange(0, len(actions) * 30 // 50) * 50 // 30
    indices = indices[indices + 1 < len(actions)]
    return obs, actions, indices


def extract(policy, source, recorded, horizon):
    obs, actions, indices = episode_features(source, recorded)
    rows = []
    outputs = []
    def take_features(_module, args, prediction):
        rows.append(args[0][:, :horizon].clone())
        outputs.append(prediction[:, :horizon].clone())

    action_head = policy.policy.model.action_head
    capture = action_head.register_forward_hook(take_features)
    try:
        for start in range(0, len(indices), 12):
            selection = indices[start:start + 12]
            first, stop = int(selection[0]), int(selection[-1]) + 1
            fields = (*CAMERAS, "joint_pos")
            arrays = {name: obs[name][first:stop][selection - first] for name in fields}
            batch = [{name: arrays[name][i] for name in fields} for i in range(len(selection))]
            policy.policy.predict_action_chunk(policy.preprocess(make_batch(batch)))
    finally:
        capture.remove()

    prediction = torch.cat(outputs)
    features = torch.cat(rows)
    targets = indices[:, None] + 1 + np.arange(horizon)[None, :] * 50 // 30
    keep = torch.from_numpy(targets < len(actions)).to(prediction.device)
    expected = torch.from_numpy(actions[np.minimum(targets, len(actions) - 1)]).to(prediction.device)
    return features[keep], prediction[keep], expected[keep]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("recorded", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    model = ChamberACT(args.checkpoint, "cuda", 30, 1)
    stats_file = next(args.checkpoint.glob("policy_postprocessor_step_0_*.safetensors"))
    statistics = load_file(stats_file, device="cuda")
    mean, std = statistics["action.mean"], statistics["action.std"].clamp_min(1e-6)
    episodes = []
    with h5py.File(args.source) as source, h5py.File(
        args.recorded, rdcc_nbytes=64 * 1024**2, rdcc_nslots=4001
    ) as recorded:
        labels = sorted(source["data"], key=lambda name: int(name.rsplit("_", 1)[-1]))
        renders = sorted(
            (k for k, v in recorded["data"].items() if "actions" in v and "obs" in v),
            key=lambda name: int(name.rsplit("_", 1)[-1]),
        )
        if len(renders) != len(labels) or len(labels) < 3:
            raise ValueError(f"Expected an aligned replay for each source episode, got {renders} for {labels}")
        for label, render in zip(labels, renders):
            features, predicted, target = extract(model, source["data"][label], recorded["data"][render], horizon=15)
            raw_prediction = predicted * std + mean
            for quaternion in (slice(3, 7), slice(10, 14)):
                flip = (raw_prediction[:, quaternion] * target[:, quaternion]).sum(-1) < 0
                target[flip, quaternion] *= -1
            residual = (target - mean) / std - predicted
            # Robot hand state is retained from the baseline. The opening
            # motions in these clips leave both grippers commanded open.
            residual[:, 14:16] = 0
            episodes.append((features, residual))
            print(f"Extracted {len(features)} target/decoder pairs from {label} ({render})", flush=True)
    # Keep an entire trajectory out of fitting so adjacent frames cannot leak.
    train_features = torch.cat([f for f, _ in episodes[:-1]])
    train_targets = torch.cat([y for _, y in episodes[:-1]])
    val_features, val_targets = episodes[-1]
    center = train_features.mean(0)
    scale = train_features.std(0).clamp_min(0.1)
    x = (train_features - center) / scale
    y_center = train_targets.mean(0)
    gram = x.T @ x / len(x)
    cross = x.T @ (train_targets - y_center) / len(x)
    eye = torch.eye(x.shape[1], device=x.device)
    val_x = (val_features - center) / scale
    baseline = val_targets.abs().mean().item()
    candidates = []
    for regularization, strength in itertools.product((0.3, 1.0, 3.0, 10.0), (0.25, 0.5, 0.75, 1.0)):
        weights = torch.linalg.solve(gram + regularization * eye, cross)
        error = (val_targets - strength * (val_x @ weights + y_center)).abs().mean().item()
        candidates.append((error, regularization, strength, weights))
    error, regularization, strength, weights = min(candidates, key=lambda candidate: candidate[0])
    print(f"Held-out normalized action MAE {baseline:.4f} -> {error:.4f} "
          f"(regularization={regularization}, strength={strength})")
    if error >= baseline:
        raise SystemExit("No update improved the held-out demonstration")
    delta_weight = (strength * weights / scale[:, None]).T.contiguous()
    delta_bias = strength * y_center - delta_weight @ center
    save_file(
        {"weight": delta_weight.cpu(), "bias": delta_bias.cpu()},
        args.output,
        metadata={"base_sha256": digest(args.checkpoint / "model.safetensors")},
    )


if __name__ == "__main__":
    main()
