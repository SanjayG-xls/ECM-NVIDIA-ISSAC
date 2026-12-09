# 9 · Vision-guided two-arm chamber opening

The [policy](../ECM%20Setup%20Procedure/examples/policy_docker/chamber_open_bimanual.py) runs autonomously against the official local evaluator. At runtime it uses the released Galbot head and wrist RGB images and robot state. The evaluator records scores and diagnostic traces separately. The scene, scoring logic and gRPC schema are the released versions.

## Wrist placement

The [synchronized reference and partial-opening comparison](reference-versus-partial.png) shows the difference between approaching the edge from below and raising both grippers from their current positions. In the latter case the pads missed the edge. [Run 16](run-16-wrist-review.png) made partial contact, and [Run 17](run-17-wrist-review.png) passed above the contact surface.

The head camera estimates the chamber front. The policy stows the arms while it docks and turns the base. It places the left finger pad at the handle to start the lift and brings the right finger under the lid to brace it. Both pad targets follow the lid hinge arc. Fresh wrist observations provide an underside cue for a bounded correction and a reduced lift rate while the brace is uncertain.

## Reproduce

From a configured checkout, run the seed-1 baseline or enable the alignment recovery for seed 42.

```bash
ECM_SEED=1 bash 1/run_ecm.sh vision --max-steps 1150
ECM_SEED=42 bash 1/run_ecm.sh vision --robust-align --max-steps 1350
```

The launcher prints the run directory with the official metrics, all three camera views and the policy snapshot. The archive includes the exact sources for [Run 19](validated-seed-1/) and the [untuned-seed retests](validated-recovery/). The active policy adds evaluator timeout recovery and runs until stopped when launched without a step limit. See the [Isaac Sim setup](../ISAAC_SETUP.md) to prepare a fresh server.

## Results

[Run 19 synchronized video](run-19-shared-lift-three-cameras.mp4) and [frame comparison](run-19-bimanual-evidence.png) show the left finger at the lid edge and the right finger under the lid during the shared lift. The evaluator awarded the first point at 5.70 seconds and the stable-open point at 11.80 seconds. The lid reached 62.69° and remained in the qualifying open range for 8.18 seconds.

| Run | Seed | Policy | Opening | Observation |
|---|---:|---|---:|---|
| [19](../7/Run-19_2026-12-09_17-58-43_UTC/) | 1 | Baseline | **2/2** | Two-arm lift and stable hold visible across all three views. |
| [20](../7/Run-20_2026-12-09_18-00-16_UTC/) | 42 | Baseline | 1/2 | Lost the full front panel in the head view during approach. |
| [21](../7/Run-21_2026-12-09_18-00-16_UTC/) | 19 | Baseline | 0/2 | Docked using a low front estimate and missed the initial contact. |
| [22](../7/Run-22_2026-12-09_18-03-09_UTC/) | 42 | Alignment recovery | **2/2** | Stable-open point at 11.86 seconds. [Synchronized contact views](run-22-bimanual-evidence.png). |
| [23](../7/Run-23_2026-12-09_18-03-09_UTC/) | 19 | Alignment recovery | **2/2** | Stable-open point at 14.90 seconds. [Synchronized contact views](run-23-bimanual-evidence.png). |
| [24](../7/Run-24_2026-12-09_18-05-28_UTC/) | 73 | Alignment recovery | **2/2** | Untuned seed. Stable-open point at 13.76 seconds. [Synchronized contact views](run-24-bimanual-evidence.png). |
| [25](../7/Run-25_2026-12-09_18-05-28_UTC/) | 103 | Alignment recovery | **2/2** | Untuned seed. Stable-open point at 11.82 seconds. [Synchronized contact views](run-25-bimanual-evidence.png). |

The official evaluator wrote a complete 23-second result and all three recorded views for Run 25. The launcher returned 143 during shutdown.

[Head-camera comparison on seeds 42 and 19](fresh-seed-approaches.png) records the baseline failures. The alignment recovery backs away from a clipped target and refines its front estimate using centered frames. All recordings are [numbered by UTC start time](../7/).

The [competition guide](https://nrp.gov.sg/SGEAIchallenge/challenge/) describes offline evaluation and the container submission requirements. The results above are from the released evaluator running locally.
