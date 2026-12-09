"""Compare ACT temporal windows on a saved demonstration without running the evaluator."""

import argparse
from pathlib import Path

import numpy as np
import torch

from examples.policy_docker.act_policy import CAMERAS, ChamberACT


def body_xy(actions):
    wheel1, wheel2, wheel3, wheel4 = actions[..., 16:20].T
    return np.stack(
        ((wheel1 + wheel2 + wheel3 + wheel4) / 4, (-wheel1 + wheel2 + wheel3 - wheel4) / 4),
        axis=-1,
    )


@torch.inference_mode()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    act = ChamberACT(args.checkpoint, "cuda", 30, 1)
    states = np.load(args.data / "joint_pos.npy")
    images = [np.load(args.data / f"{name}.npy", mmap_mode="r") for name in CAMERAS]
    target = np.load(args.data / "actions.npy")
    predictions = []
    for start in range(0, len(states), 16):
        end = start + 16
        batch = {"observation.state": torch.from_numpy(states[start:end].copy())}
        for name, camera in zip(CAMERAS, images):
            frame = torch.from_numpy(camera[start:end].copy())
            batch[f"observation.images.{name}"] = frame.permute(0, 3, 1, 2).float().div_(255)
        chunk = act.policy.predict_action_chunk(act.preprocess(batch))
        predictions.append(chunk)
    chunks = torch.cat(predictions)
    print(f"Checkpoint {args.checkpoint.parent.name}, {len(target)} synchronized observations")
    for window in (100, 15, 5, 1):
        rows = []
        for frame in range(len(target)):
            offsets = torch.arange(min(window, frame + 1), device=chunks.device)
            weights = torch.exp(offsets * act.policy.config.temporal_ensemble_coeff)
            rows.append((chunks[frame - offsets, offsets] * (weights / weights.sum()).unsqueeze(1)).sum(0))
        actions = act.postprocess(torch.stack(rows)).cpu().numpy()
        base_error = np.linalg.norm(body_xy(actions) - body_xy(target), axis=-1)
        arm_error = np.mean(
            [np.linalg.norm(actions[:, cols] - target[:, cols], axis=-1) for cols in (slice(0, 3), slice(7, 10))],
            axis=0,
        )
        print(
            f"window {window:3d}  approach base {base_error[:120].mean():.3f} m/s  "
            f"lift base {base_error[120:300].mean():.3f} m/s  lift arm {arm_error[120:300].mean():.3f} m"
        )


if __name__ == "__main__":
    main()
