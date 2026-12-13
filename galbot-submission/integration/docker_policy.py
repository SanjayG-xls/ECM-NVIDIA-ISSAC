"""Public-observation Galbot policy for the evaluator's gRPC service."""

import cv2
import numpy as np

from examples.policy_docker.example_policy import main as serve
from integration.full_opening import build_opening
from integration.motion import frames
from integration.policy import ChamberServiceTail
from stage4.math3d import action


class EpisodePolicy:
    def __init__(self):
        self.opening = build_opening()
        self.tail = None
        self.hold_command = None

    def step(self, obs):
        if self.hold_command is not None:
            return self.hold_command
        if self.tail is None:
            command = self.opening.step(obs)
            failure = self.opening.phase in ("park_failed", "grasp_failed", "packing_failed")
            if self.opening.phase == "packing_done" and self.opening.phase_age >= 75:
                self.tail = ChamberServiceTail()
        else:
            command = self.tail.step(obs)
            failure = self.tail.failure
        if failure:
            _, wrists, _ = frames(obs)
            # Retain the current grasp and keep the base stopped after a failure.
            self.hold_command = action(*wrists, left_grip=command[14], right_grip=command[15])
            print(f"Policy hold after failure: {failure if self.tail else self.opening.phase}", flush=True)
            return self.hold_command
        return command


class BatchedPolicy:
    def __init__(self):
        self.episodes = {}

    def reset(self, env_index):
        self.episodes.pop(env_index, None)

    def act(self, observations):
        commands = []
        for i, obs in enumerate(observations):
            if i not in self.episodes:
                self.episodes[i] = EpisodePolicy()
            commands.append(self.episodes[i].step(obs))
        return np.stack(commands)


if __name__ == "__main__":
    cv2.setNumThreads(1)
    serve(BatchedPolicy)
