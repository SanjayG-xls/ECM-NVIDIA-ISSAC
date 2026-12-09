# ECM 2027 Chamber Service

This folder contains the Galbot-Mobile Chamber Service work from the Vast setup. The project source revision used for the runs was `3639422`.

- [Policy and teleoperation config](ECM%20Setup%20Procedure/) contains the ACT gRPC client and the desktop Galbot keyboard config. Copy these files to the matching paths in the project.
- [Environment server patch](env-server-cpu-threads.patch) adds the optional `ROBOFINALS_EVAL_CPU_THREADS` setting. Apply it from the repository root with `git apply ECM-2027-Work/env-server-cpu-threads.patch`.
- [Tools](tools/) and [server configs](configs/) contain the local smoke test, replay and ACT launchers, camera checks, and Chamber Service server settings. They snapshot the Vast layout, including its paths, display, and shader cache. Set up Isaac Sim and Isaac Lab using the repository instructions and restore each launcher's local inputs or update its paths for your machine.
- [Models](models/) links to the organizer's pinned ACT checkpoints and lists each file's SHA-256.
- [Recordings](recordings/) contains generated MP4s, grouped by the original local run directory.

## Chamber opening

The [action replay](recordings/open-chamber-action-20261209T160619Z-vNnfJdTX/isaac_replay_action_action.mp4) scored **2/2** for chamber opening using recorded actions from an official demonstration. Demonstration source [SG Embodied AI Challenge ECM 2027 simulation data](https://huggingface.co/datasets/sgeaichallenge/ecm2027_sim_data).

The best [closed-loop ACT run](recordings/chamber-act-20261209T162321Z-j1WOq6tO/first_person_camera_rgb.mp4) scored **1/2** on the same stage. The policy lifted the lid without earning the stable placement point.
