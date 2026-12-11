# Isaac Sim runs · December 11, 2026

Isaac Sim 6.0.1 ran on an RTX 4060 Ti using the repository's [setup guide](../ISAAC_SETUP.md). Scores below come from the bundled evaluator. The evaluator's scoring logic and scene physics were unchanged.

| Run | Opening | Extraction | Packing | Evidence |
| --- | ---: | ---: | ---: | --- |
| Seed 42 autonomous high-tray approach | 2/2 | 1/1 | 1/1 | [Recording](best-autonomous/tasks-1-to-3-autonomous-success.mp4), [metrics](best-autonomous/metrics.json) |
| Organizer action replay | 2/2 | 1/1 | 1/1 | [Recording](placement-study/organizer-replay.mp4), [metrics from the scoring replay](placement-study/organizer-replay.json) |
| Guided descent after demonstrated approach | 2/2 | 1/1 | 1/1 | [Metrics](placement-study/guided-descent.json) |
| 55 mm higher release after demonstrated approach | 2/2 | 1/1 | 1/1 | [Metrics](placement-study/low-drop.json) |
| Hands-free vertical release with the lid ending near 79° | 2/2 | 0/1 | 0/1 | [Recording](lid-diagnostics/vertical-clearance-release.mp4), [metrics](lid-diagnostics/vertical-clearance-metrics.json) |
| Combined policy using the recorded vertical opening | 2/2 | 0/1 | 0/1 | [Recording](baseline-vertical/recording.mp4), [metrics](baseline-vertical/metrics.json), [client log](baseline-vertical/client.log) |

The autonomous 4/4 run used temporary wrist support for the lid. Its packing controller raises the wrist target by 10 cm to 1.43 m before moving toward the tray and lowers vertically over the tray. The hands-free experiments are a separate policy path. In the baseline combined run, the wrist remained about 25 cm from its release target and timed out before extraction could start.

The [arm-free lid sweep](lid-diagnostics/angles.csv) initialized the original chamber joints from the organizer reference, released them, and measured the result under the original physics. The lid stayed at 90° for eight seconds from rest and settled at 89.61° when initialized with a 40°/s closing velocity. This is diagnostic evidence, outside evaluation.

## Reproduce

Run from the repository root with the headless license acceptance described in the setup guide.

```bash
env -u DISPLAY ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 ECM_POLICY_TIMEOUT=1800 \
  ECM_VISION_POLICY_DIR="$PWD/10-task2/run31-policy" \
  bash 1/run_ecm.sh vision --pack --precision-grasp --robust-align --max-steps 2200

env -u DISPLAY bash 1/run_tasks_1_to_3.sh
env -u DISPLAY bash 1/run_tasks_1_to_3.sh --lid-release retract
env -u DISPLAY bash 1/run_tasks_1_to_3.sh --lid-release outward
```

[Download the PDF run report](ECM-Isaac-Sim-Best-Runs-2026-12-11.pdf).

## Additional evidence

- The [stationary withdrawal video](grip-diagnostics/stationary-withdrawal-wafer-slip.mp4) shows the wafer held during the stationary pull and slipping after the base starts to retreat. See the [grip trace](grip-diagnostics/client.log).
- The [straight-retraction attempt](retract/launch.log) timed out waiting for the evaluator during a cold shader-cache startup. Its [short recording](retract/recording.mp4) covers initialization. No policy actions were scored.
- The [outward-release trial](outward/recording.mp4) cleared the left wrist, but the lid fell to 25.3° after reaching 90°. The policy stopped before extraction and scored 2/2 for opening, 0/1 for extraction, and 0/1 for packing. See the [metrics](outward/metrics.json) and [client log](outward/client.log).
