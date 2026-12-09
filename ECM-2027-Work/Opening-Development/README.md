# Chamber opening development

These are local development runs of the first Chamber Service stage on 9 December 2026. The organizer's evaluator awards one point for lifting the lid and another for holding it open and nearly stationary for one continuous second. Each numbered directory records the UTC start time, score, and camera views. An interrupted run carries the score recorded at interruption.

The policy uses the released gRPC observation and action interface. The optional evaluator trace records lid state for post-run inspection. The trace stays outside the policy and leaves the scoring logic intact. No competition submissions were made.

## Results

| Run (UTC) | Policy change | Local opening score |
|---|---|---|
| [01 · 16:49:46](Run-01_2026-12-09_16-49-46_UTC/) | Checkpoint 40000, shorter action ensemble | 1/2 |
| [02 · 16:51:42](Run-02_2026-12-09_16-51-42_UTC/) | Checkpoint 50000, shorter ensemble | 0/2 at interruption |
| [03 · 17:01:08](Run-03_2026-12-09_17-01-08_UTC/) | Fitted action-head update | 0/2 |
| [04 · 17:03:28](Run-04_2026-12-09_17-03-28_UTC/) | Head-camera lateral base correction | 1/2 |

Run 4 lifted the lid to 3.8 degrees at its peak. The local evaluator requires at least 40 percent of the hinge's range and one continuous second of stability for the second point. The action-head update reduced normalized error on the held-out demonstration from 0.3254 to 0.2994. Its live test did not earn a lift point.

## Code

- [ACT client](tools/act_policy.py) adds a configurable temporal ensemble window, an optional fitted action-head update, and an optional lateral correction from the head camera. The correction changes only the sideways base command when the chamber front is confidently visible. Copy it to `examples/policy_docker/act_policy.py` in the simulator checkout.
- [Offline comparison](tools/compare_opening_act.py) compares ensemble windows over synchronized observations from one successful action replay. Its error figures measure agreement with the recorded controls.
- [Clip preparation](tools/prepare_opening_clips.py) crops corrected demonstrations around a confirmed stable opening. [Demonstration sources](demonstration-sources.json) records the pinned inputs and their checksums. Render the clips with the repository action replay tool using `--replay_all_clips --enable_cameras`.
- [Action-head fitting](tools/fit_opening_head.py) fits a regularized output-layer update to corrected demonstrations and holds out an entire episode for validation. It uses an HDF5 file with corrected source actions and a separate HDF5 replay recording with synchronized camera observations. The script uses the existing ACT environment with h5py installed.
- [Local launcher](tools/run_chamber_act.sh) runs the policy and evaluator with the Vast setup paths. [Local trace patch](tools/local-lid-trace.patch) enables the optional recorder via `ECM_LOCAL_LID_TRACE=1`.
- [Video archive tool](tools/archive_opening_run.py) exports the three camera views with browser-compatible MP4 indexing and UTC run names.

Model and demonstration sources are the [organizer's ACT checkpoints](https://huggingface.co/sgeaichallenge/ecm27_sim_track) and [official simulation demonstrations](https://huggingface.co/datasets/sgeaichallenge/ecm2027_sim_data). Runtime restrictions and allowed observations follow the [organizer's FAQ](https://docs.google.com/document/d/1BhqCn5QO8kWDkaibk2TsQPP3jNJ4uTyVRjx2UktMkZA/edit).
