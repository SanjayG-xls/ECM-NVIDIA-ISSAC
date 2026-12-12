# Task 5 replacement wafer study

This work uses `/root/ECM-NVIDIA-ISSAC/ECM Setup Procedure/.venv` and the existing evaluator. All outputs live under `.ecm-local/task5`.

## Reference

`inspect_reference.py` analyzes the organizer's full 3958-step demonstration. Replacement motion begins at frame 3367 and the right gripper releases at frame 3627. The recorded final center is approximately `(-0.525187, -0.246215, 0.989396)` m, 4.019 mm from the original part's settled center. These are dataset measurements, not live verification results.

The full reference run uses the repository `scripts/run_replay_eval.sh` action mode with the original reset state, retaining every earlier stage and its scoring prerequisites. Camera capture is disabled for this first diagnostic to establish physical replay and scoring independently of the earlier RTX capture problem.

## Placement comparison

`prepare_trials.py` creates two action trajectories with the identical original reset state and 3551-action prefix. Both retain the demonstrated right-gripper grasp and use the demonstrated seating pose. Guided descent takes 100 control steps followed by 50 closed-gripper settling steps. Slow seating takes 250 descent steps and 100 settling steps. Both use a smooth Cartesian transition and quaternion SLERP, then the demonstrated release and withdrawal suffix.

These are staged action trajectory experiments. They do not constitute an autonomous visual localization or grasp policy. No privileged state is used to move the wafer during rollout. The evaluator, physics and action interface remain unchanged.

Generate once, then run sequentially from the repository root:

```bash
"ECM Setup Procedure/.venv/bin/python" stage5_disk_install/prepare_trials.py
bash stage5_disk_install/run_trials.sh
```

Run the interpolation regression checks:

```bash
"ECM Setup Procedure/.venv/bin/python" -m unittest discover -s stage5_disk_install/tests -v
```

The two offline checks passed. Live evaluator results and videos remain pending until the physical replay finishes.

## Verified baseline result

The full 3958-action organizer replay completed with exit code 0. The official evaluator awarded opening 2/2, extraction 1/1, packing 1/1, wiping 2/6 and replacement 0/2. Missing prerequisites are the four chamber wall wiping points. Stage 5 remains gated. See `.ecm-local/task5/reference/metrics.json` and `task5_result.json`.

The queued seating comparison was stopped after this prerequisite failure was established. Both trial inputs exist, but no completed comparison, autonomous production policy or camera recording is claimed. A prerequisite trajectory that earns all four wall-wiping points is needed to validate official Task 5 scores without altering evaluator state. Existing teammate changes were preserved.

## Camera recording and prerequisite diagnosis

`record_run.sh [variant] [actions.hdf5]` creates a timestamped directory under `.ecm-local/task5/runs/`. The isolated `recorded_replay.py` entry point retains the stock action replay and records the head and both wrist cameras through independent FFmpeg encoders. Each directory includes the exact command, scenario manifest, simulator log, replay action source and, when evaluation finishes, official metrics and object/robot diagnostics. The launcher copies the working shader cache into each run, uses the evaluator's eight-thread Kit/USD limit and one-thread PyTorch/BLAS. Textured diagnostic rendering is used for camera inspection. These are execution and visual settings, not scene physics or scoring changes.

The first two camera attempts stalled before their first frame. Warm shader-cache copying resolved startup. Subsequent short runs were preserved while recording performance was tuned. Those attempts are incomplete and provide no official Task 5 result. `summarize_runs.py` verifies video decoding and explicitly reports Task 5 eligibility.

The prior complete replay's measured closest wall distances were 83.3 mm for negative X, 78.4 mm for positive X, 154.8 mm for negative Y and 56.4 mm for positive Y. The evaluator requires a nearest-face distance at most 80 mm, an in-cavity center, actual declared sponge contact and at least 0.5 s continuous contact. Distance alone does not establish contact.

`prepare_wipe_trial.py` generates staged diagnostic action trajectories with contact dwells at measured approach frames. Offset scale zero changes duration only. Offset scale one adds a right-arm translation derived from the recorded robot base orientation and measured face distance, aiming for a 40 mm center-to-face distance. Both retain recorded grasp and orientation. These are trials that require live validation, not a verified autonomous wiping policy.

## Completed camera validation on 11 December

The full camera baseline recorded exactly 3958 frames in each stream (79.16 s), then was killed during post-rollout export before metrics were saved. The earlier completed non-camera baseline remains the source of its reported 2/6 wiping and 0/2 Task 5 scores. The incomplete dwell-only attempt ended near frame 400 and provides no wiping result.

The `20261211T170833Z-wall-correction-X6Tbs9zU` run completed 4958 actions with exit code 0 and three complete camera streams. Final official scores were opening 2/2, extraction 1/1, packing 1/1, wiping 2/6 and Task 5 0/2. All four wall-wiping flags remained false. Sampled wall-contact timers peaked at 0, 0, 0 and 0.34 s, below the required 0.5 s. Floor contact was credited. Task 5 never became eligible.

At diagnostic frame 4950, replacement center error was 31.79 mm. This measures position only and does not establish physical seating or an official installation point. The two seating variants remain untested from an eligible starting condition. No end-to-end autonomous success is claimed.

Full recordings, exact command, scenario, copied runner, evaluator metrics, telemetry and decode checks are under `.ecm-local/task5/runs/20261211T170833Z-wall-correction-X6Tbs9zU/`. The all-run table is `.ecm-local/task5/run_summary.md`. Short side-by-side videos are `/home/dev3/task5-test-videos/correction-task5-head-right-wrist.mp4` and `/home/dev3/task5-test-videos/failed-wall-contact.mp4`. The videos use textured diagnostic rendering, which displays metallic fixture surfaces darkly.

Reproduce the recorded correction attempt from the repository root:

```bash
bash stage5_disk_install/record_run.sh wall-correction "$PWD/.ecm-local/task5/wall-correction/actions.hdf5"
```

The concrete remaining prerequisite is a physically retained sponge and sustained contact with all four vertical chamber faces. The attempted staged translation corrections failed to establish that contact. Official Task 5 policy and seating comparison remain pending this prerequisite.
