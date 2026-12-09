# Two-arm chamber opening development

The optional policy in [the simulator policy](../ECM%20Setup%20Procedure/examples/policy_docker/act_policy.py) coordinates the two wrists using the existing evaluator interface. `--bimanual-lid` enables the brace and shared lift. Add `--bimanual-visual-align` to align the base with the chamber front using the head camera before attempting the brace.

The policy uses the official RGB observations and measured wrist positions. Evaluation-side lid traces stay separate from policy inference. The evaluator's scoring logic remains unchanged.

The development brace targets roughly 0.73 m of lateral spacing, based on four organizer demonstrations. The controller ramps the lateral commands, checks measured wrist geometry, and coordinates the upward commands when the brace check passes. Wrist geometry is a readiness proxy. Physical contact must be verified separately.

Source [organizer's two-arm demonstration](https://nrp.gov.sg/SGEAIchallenge/) and [organizer's FAQ](https://docs.google.com/document/d/1BhqCn5QO8kWDkaibk2TsQPP3jNJ4uTyVRjx2UktMkZA/edit).

## Local results

| Run | Opening score | Peak angle | Bimanual phase |
|---|---|---|---|
| [05](../7/README.md#run-05) | 0/2 | 0.00° | Brace only |
| [06](../7/README.md#run-06) | 0/2 | 0.00° | Shared lift commands |
| [07](../7/README.md#run-07) | 0/2 | 0.37° | Approach only |
| [08](../7/README.md#run-08) | 0/2 | 0.15° | Approach only |
| [09](../7/README.md#run-09) | 1/2 | 10.85° | Approach only |
