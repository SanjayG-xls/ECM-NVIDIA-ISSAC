# Clean checkout verification

On 2026-12-09, the handoff was tested in a fresh HTTPS clone using the already installed Isaac Sim 6.0.1 and ACT runtime on the Vast RTX 4090. The test reused the existing RTX shader cache.

- The setup's Git LFS recovery materialized 99 tracked files. Git LFS fsck passed and the checkout had zero remaining LFS pointers.
- The pinned demonstration archive and all seven files for ACT checkpoint 40000 downloaded and passed their size and SHA-256 checks. The rebuilt replay matched the original core actions, starting joint positions and saved lid states.
- The rebuilt replay completed 620 steps and scored **2/2**. [Replay video](../../2/02-clean-checkout-replay.mp4)
- A headless Xvfb run accepted all 12 official example-policy steps. It returned 77 finite joint positions and confirmed non-constant images from all three cameras. The camera frames and short recordings are in this folder.
- The newly downloaded ACT checkpoint passed offline GPU inference with both bimanual options enabled. The ACT dependency lock resolved in a fresh Python 3.12 environment.

Isaac Sim was installed and validated originally on the same driver. These recovery checks reused its installed environment. Installation and driver compatibility on a replacement instance still depend on that instance's image, GPU driver and download access.
