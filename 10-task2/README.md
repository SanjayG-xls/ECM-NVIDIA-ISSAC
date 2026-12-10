# Task 2 wafer extraction

The [run index](index.csv) lists the recorded trials and their evaluator scores. Run 84 reproduced Run 31 on seed 42. The left wrist supported the lid at 59.3–59.6° during grasp and lift, and the right hand withdrew with the wafer. Isaac awarded 2/2 for opening and 1/1 for extraction.

From the repository root, run the saved Run 31 policy on a configured Isaac Sim host:

```bash
ECM_SEED=42 ECM_SERIALIZE_SHADER_COMPILES=0 ECM_LOCAL_LID_TRACE=1 \
  ECM_VISION_POLICY_DIR="$PWD/10-task2/run31-policy" \
  bash 1/run_ecm.sh vision --extract --robust-align --max-steps 1500
```

The organizer action replay scored all three points with the lid at 90° during extraction. This is a demonstration reference. The autonomous hands-free trials did not reproduce that result.
