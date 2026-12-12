"""Run the stock action replay with three independent live camera encoders."""
import atexit
import os
os.environ["PXR_WORK_THREAD_LIMIT"] = "8"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
import json
from pathlib import Path
import runpy
import subprocess
import sys
import numpy as np
import torch
torch.set_num_threads(1)
from robofinals.utils import video_recorder

CAMERAS = ('first_person_camera_rgb', 'left_hand_camera_rgb', 'right_hand_camera_rgb')

class ThreeCameraRecorder:
    def __init__(self, replay_mp4_path, *args, **kwargs):
        self.directory = Path(replay_mp4_path).parent
        self.encoders = {}
        self.frames = 0
        atexit.register(self.shutdown)

    def add_frame(self, obs, camera_names):
        for name in CAMERAS:
            if name not in obs:
                raise RuntimeError(f'Required camera missing: {name}')
            value = obs[name]
            frame = value.detach().cpu().numpy() if hasattr(value, 'detach') else np.asarray(value)
            if frame.ndim == 4:
                frame = frame[0]
            frame = np.ascontiguousarray(frame, dtype=np.uint8)
            if name not in self.encoders:
                height, width = frame.shape[:2]
                command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-n', '-f', 'rawvideo',
                           '-pix_fmt', 'rgb24', '-s', f'{width}x{height}', '-r', '50', '-i', 'pipe:0',
                           '-an', '-c:v', 'libx264', '-threads', '1', '-preset', 'ultrafast', '-crf', '23',
                           '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(self.directory / f'{name}.mp4')]
                self.encoders[name] = subprocess.Popen(command, stdin=subprocess.PIPE)
            self.encoders[name].stdin.write(frame.tobytes())
        self.frames += 1
        if self.frames % 100 == 0:
            print(f'Task5 camera recording: {self.frames} frames', flush=True)

    def shutdown(self):
        encoders, self.encoders = self.encoders, {}
        for encoder in encoders.values():
            encoder.stdin.close()
        for encoder in encoders.values():
            if encoder.wait(timeout=60):
                raise RuntimeError('Camera encoder failed')
        if encoders:
            (self.directory / 'recording.json').write_text(json.dumps({'frames': self.frames, 'fps': 50, 'cameras': CAMERAS}, indent=2)+'\n')

from isaaclab.app import AppLauncher
AppLauncher._SIM_APP_CFG_TYPES.setdefault('limit_cpu_threads', [int])
AppLauncher._SIM_APP_CFG_TYPES.setdefault('renderer', [str])
AppLauncher._SIM_APP_CFG_TYPES.setdefault('minimal_shading_mode', [int])
_original_init = AppLauncher.__init__
def _limited_init(self, launcher_args=None, **kwargs):
    if launcher_args is not None:
        if isinstance(launcher_args, dict):
            launcher_args['limit_cpu_threads'] = 8
            launcher_args['renderer'] = os.environ.get('TASK5_RENDERER', 'MinimalRendering')
            launcher_args['minimal_shading_mode'] = 2
        else:
            setattr(launcher_args, 'limit_cpu_threads', 8)
            setattr(launcher_args, 'renderer', os.environ.get('TASK5_RENDERER', 'MinimalRendering'))
            setattr(launcher_args, 'minimal_shading_mode', 2)
    else:
        kwargs['limit_cpu_threads'] = 8
    _original_init(self, launcher_args, **kwargs)
AppLauncher.__init__ = _limited_init
from robofinals.applications.replay import ReplayApplication
_replay_init = ReplayApplication.__init__

class ScoreDiagnostics:
    def __init__(self, env):
        self.env = env
        directory = Path(sys.argv[sys.argv.index('--dataset_file') + 1]).parent
        self.directory = directory
        self.file = (directory / 'telemetry.jsonl').open('x')
        atexit.register(self.file.close)

    def on_session_start(self, context):
        return None

    def on_transition(self, context, transition):
        frame = context.frame_index
        if frame % 10:
            return
        task = self.env.cfg.isaaclab_arena_env.task
        if task._point_flags is None:
            return
        scores = task._episode_metrics()
        sponge = task._asset_pos_w(self.env, 'spongebody')[0].detach().cpu().numpy()
        reference = task._old_part_ref[0].detach().cpu().numpy()
        rel = sponge - reference
        distances = [float(rel[0] + task.CHAMBER_INNER_HALF_X),
                     float(task.CHAMBER_INNER_HALF_X - rel[0]),
                     float(rel[1] + task.CHAMBER_INNER_HALF_Y),
                     float(task.CHAMBER_INNER_HALF_Y - rel[1]),
                     float(rel[2] + task.CHAMBER_FLOOR_BELOW_PART_M)]
        contact = bool(task.check_declared_contact(self.env, ('spongebody', 'chamber'))[0].item())
        row = {'frame': frame, 'simulation_time_s': frame * .02, 'scores': scores,
               'sponge_position_m': sponge.tolist(), 'face_distances_m': distances,
               'declared_sponge_chamber_contact': contact,
               'face_contact_timers_s': task._face_time[0].detach().cpu().tolist()}
        row['replacement_position_m'] = task._asset_pos_w(self.env, 'Chamber002_01')[0].detach().cpu().tolist()
        disk = self.env.scene['Chamber002_01']
        row['disk_quaternion_wxyz'] = disk.data.root_quat_w[0].detach().cpu().tolist()
        row['disk_linear_velocity_m_s'] = disk.data.root_lin_vel_w[0].detach().cpu().tolist()
        robot = self.env.scene['robot']
        row['gripper_joint_positions'] = robot.data.joint_pos[0, [65, 69]].detach().cpu().tolist()
        row['original_reference_m'] = reference.tolist()
        self.file.write(json.dumps(row) + '\n')
        (self.directory / 'metrics_snapshot.json').write_text(json.dumps({'chamber_process': scores, 'frame': frame}, indent=2)+'\n')
        self.file.flush()
        if frame % 100 == 0:
            print('Task5 diagnostic', frame, scores['stage_scores'], flush=True)

    def on_session_close(self, context, error):
        self.file.close()

def _diagnostic_replay_init(self, lifecycle, decoder=None, *, profile='action', observers=()):
    observers = tuple(observers)
    if observers and hasattr(observers[0], 'env'):
        observers += (ScoreDiagnostics(observers[0].env),)
    _replay_init(self, lifecycle, decoder, profile=profile, observers=observers)

ReplayApplication.__init__ = _diagnostic_replay_init

video_recorder.VideoProcessor = ThreeCameraRecorder
sys.argv[0] = 'replay_action_demo'
runpy.run_module('robofinals.applications.replay.entrypoints.replay_action_demo', run_name='__main__')
