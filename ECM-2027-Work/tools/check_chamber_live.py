import os
from pathlib import Path
import time

import cv2
import grpc
import numpy as np

from examples.policy_docker.example_policy import ExamplePolicy, decode
from robofinals.distributed import policy_v1_pb2 as pb
from robofinals.distributed.grpc_policy import PolicyClient

output = Path(os.environ["ECM_RUN_DIR"])
server_pid = int(os.environ["ECM_SERVER_PID"])
camera_names = (
    "first_person_camera_rgb",
    "left_hand_camera_rgb",
    "right_hand_camera_rgb",
)
with grpc.insecure_channel("127.0.0.1:50000", options=[("grpc.max_receive_message_length", 64 * 1024 * 1024)]) as channel:
    readiness = grpc.channel_ready_future(channel)
    deadline = time.monotonic() + 230
    while True:
        try:
            readiness.result(timeout=2)
            break
        except grpc.FutureTimeoutError:
            try:
                os.kill(server_pid, 0)
            except ProcessLookupError:
                raise RuntimeError("Evaluator exited before opening its gRPC listener") from None
            if time.monotonic() >= deadline:
                raise RuntimeError("Evaluator did not open its gRPC listener within 230 seconds") from None
    print("Chamber Service gRPC listener ready")
    client = PolicyClient(channel)
    transition = client.get_observation(pb.Empty(), timeout=30)
    assert len(transition.observations) == 1
    policy = ExamplePolicy()
    initial = decode(transition.observations[0])
    for step in range(12):
        rows = policy.act([decode(obs) for obs in transition.observations])
        transition = client.step(pb.ActionBatch(actions=[pb.Action(values=row) for row in rows]), timeout=25)
        assert list(transition.terminated) == [False] and list(transition.truncated) == [False]
        if step in (0, 11):
            print(f"Accepted official example-policy action {step + 1} of 12")
    final = decode(transition.observations[0])
    np.testing.assert_allclose(final["actions"], rows[0], rtol=1e-6, atol=1e-6)
    assert np.isfinite(final["joint_pos"]).all() and np.isfinite(final["eef_pos"]).all()
    joint_change = np.max(np.abs(final["joint_pos"] - initial["joint_pos"]))
    print(f"77 finite Galbot joint positions; max change {joint_change:.6f} rad")
    for name in camera_names:
        image = final[name]
        assert image.max() > image.min(), f"Blank or constant frame in {name}"
        assert cv2.imwrite(str(output / f"{name}.png"), cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
        print(f"{name}: {image.shape}, RGB range {image.min()}–{image.max()}")
print("Live Chamber Service smoke test passed")
