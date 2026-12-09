# 4 · ACT checkpoint and fitted update

[sources.json](sources.json) pins the organizer's three baseline checkpoints. The setup downloads checkpoint 40000. For another checkpoint, use `1/fetch_assets.py --checkpoint 45000` or `--checkpoint 50000`, then point `ECM_ACT_CHECKPOINT` at the downloaded `pretrained_model` directory.

[opening-head.safetensors](opening-head.safetensors) is our optional fitted update for checkpoint 40000. Pass `--opening-head "$PWD/4/opening-head.safetensors"` to `1/run_ecm.sh act` to reproduce that variant, which scored 0/2 in Run 03.
