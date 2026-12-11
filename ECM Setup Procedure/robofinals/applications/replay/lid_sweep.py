"""Diagnostic-only free release of the chamber lid without robot contact."""

import csv

import h5py
import numpy as np
import torch


def measure_lid_release(env, reference, output):
    task = env.cfg.isaaclab_arena_env.task
    chamber = env.scene.articulations[task.chamber.name]
    names = tuple(chamber.data.joint_names)
    lid = names.index(task.chamber.lid_joint_names[0])
    with h5py.File(reference) as data:
        opening = data["data/demo_0/states/articulation/Chamber001_01/joint_position"][:620]
    if opening.shape[1] != len(names) or lid != 0:
        raise ValueError(f"Unexpected chamber joint layout: {names}")
    angles, samples = np.unique(-np.rad2deg(opening[:, lid]), return_index=True)
    dt = env.physics_dt
    fields = ("commanded_deg", "initial_closing_deg_s", "time_s", *names)
    releases = [(degree, 0, 2.) for degree in (*range(0, 70, 5), *range(70, 91), 89.9, 89.99)]
    releases.extend((90, speed, 8.) for speed in (0, 2, 5, 10, 20, 40))
    with output.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for degree, speed, duration in releases:
            env.reset(seed=env.cfg.seed)
            pose = np.array([np.interp(degree, angles, opening[samples, j]) for j in range(len(names))])
            pose[lid] = -np.deg2rad(degree)
            position = torch.as_tensor(pose[None], device=env.device, dtype=torch.float32)
            chamber.write_joint_position_to_sim_index(position=position)
            velocity = torch.zeros_like(position)
            velocity[0, lid] = np.deg2rad(speed)
            chamber.write_joint_velocity_to_sim_index(velocity=velocity)
            for step in range(round(duration / dt) + 1):
                if step:
                    env.sim.step(render=False)
                    chamber.update(dt)
                if step == 0 or step % round(.1 / dt) == 0:
                    measured = chamber.data.joint_pos[0].detach().cpu().numpy()
                    writer.writerow((degree, speed, round(step * dt, 4), *np.rad2deg(measured)))
            stream.flush()
            final = -np.rad2deg(chamber.data.joint_pos[0, lid].item())
            print(f"Lid release {degree:g}° at {speed:g}°/s closing over {duration:g}s -> {final:.2f}°", flush=True)
