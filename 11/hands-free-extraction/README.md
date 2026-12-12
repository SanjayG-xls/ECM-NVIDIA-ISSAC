# Hands-free opening and wafer extraction

Use the raised wrist approach and organizer contact path that previously held the lid at 90 degrees after both wrists retracted. Keep that opening motion fixed. Use the best extraction settings from the ten-trial comparison, with the established grasp and lift poses. Run opening and extraction in one episode.

Pass only if the local evaluator awards 2/2 for opening and 1/1 for extraction, the robot retains the wafer after withdrawal, and the lid trace confirms it stays upright from hands-clear verification through the end. Use camera observations for control and the simulator angle trace for post-run validation. Record the head and both wrists. If the run fails, identify whether clearance, the camera check, grasp, or withdrawal stopped it before changing the next trial.

The launch command uses the setup guide's headless license acceptance:

```bash
env -u DISPLAY ECM_WORK_DIR="$PWD/11/hands-free-extraction" \
  ECM_SHADER_CACHE="$PWD/.ecm-local/shader-cache" ECM_SEED=42 \
  ECM_SERIALIZE_SHADER_COMPILES=0 ECM_POLICY_TIMEOUT=1800 \
  bash 1/run_ecm.sh vision --extract --park-lid --lid-release organizer-contact \
  --robust-align --max-steps 2500
```
