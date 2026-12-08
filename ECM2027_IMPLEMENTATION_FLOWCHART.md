# ECM 2027 Workstation Setup

```mermaid
flowchart TD
    A([Start]) --> B[SSH into Ubuntu RTX 5090 server]
    B --> C[Check Ubuntu, sudo, CPU, RAM and disk]
    C --> D{Host ready?}
    D -- No --> C
    D -- Yes --> E[Prepare Ubuntu, Git LFS and persistent workspace]
    E --> F[Install and verify NVIDIA driver]
    F --> G{RTX 5090 visible in nvidia-smi?}
    G -- No --> F
    G -- Yes --> H[Create Python 3.12 ECM virtual environment]
    H --> I[Install ECM-pinned Isaac Sim, Isaac Lab and PyTorch dependencies]
    I --> J{GPU-enabled Python environment works?}
    J -- No --> I
    J -- Yes --> K[Launch Isaac Sim; verify RTX rendering and PhysX]
    K --> L{Isaac Sim works?}
    L -- No --> K
    L -- Yes --> M[Run an Isaac Lab sample]
    M --> N[Clone ECM repository, fetch Git LFS assets and install dependencies]
    N --> O[Run ECM environment checker]
    O --> P{Environment check passes?}
    P -- No --> N
    P -- Yes --> Q[Launch Chamber Service with Galbot-Mobile]
    Q --> R[Check robot, cameras and example policy connection]
    R --> S{Simulation and control checks pass?}
    S -- No --> Q
    S -- Yes --> T[Connect from Windows using VS Code Remote - SSH]
    T --> U[Install Codex CLI on Ubuntu and configure safe permissions]
    U --> V[Optional: connect Antigravity app over SSH, or install Gemini CLI / Claude Code]
    V --> W[Set up tmux, GPU monitoring, persistent logs and storage]
    W --> X{Files persist and workstation restarts successfully?}
    X -- No --> W
    X -- Yes --> Y([ECM 2027 cloud robotics workstation ready])
    Y --> R0[Before each run: verify GitHub LFS and Drive capacity]
    R0 --> R1[Commit code and config; assign a unique run ID]
    R1 --> R2[Run simulation and save outputs, logs and manifest]
    R2 --> R3[Back up code and run files to GitHub and Google Drive]
    R3 --> R4{Both backups verified?}
    R4 -- No --> R5[Fix destination; keep server copy]
    R5 --> R3
    R4 -- Yes --> R6([Run safely backed up])

    subgraph OPTIONAL[Optional tools]
        Z[Conda for separate projects]
        AA[Docker and NVIDIA Container Toolkit for GPU containers]
        AB[WebRTC streaming for remote visual access]
    end

    H -. Separate environment only .-> Z
    F -. Only if a container needs GPU .-> AA
    K -. For visual access .-> AB
```

