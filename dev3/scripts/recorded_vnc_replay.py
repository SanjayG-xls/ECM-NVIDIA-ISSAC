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
            if name == CAMERAS[0]:
                if self.frames == 0:
                    import omni.ui as ui
                    self.live_image = ui.ByteImageProvider()
                    self.live_window = ui.Window("Live Robot Head Camera", width=900, height=700)
                    with self.live_window.frame:
                        ui.ImageWithProvider(self.live_image)
                height, width = frame.shape[:2]
                rgba = np.full((height, width, 4), 255, dtype=np.uint8)
                rgba[:, :, :3] = frame
                self.live_image.set_bytes_data(list(rgba.tobytes()), [width, height])
            if name not in self.encoders:
                height, width = frame.shape[:2]
                command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-n', '-f', 'rawvideo',
                           '-pix_fmt', 'rgb24', '-s', f'{width}x{height}', '-r', '50', '-i', 'pipe:0',
                           '-an', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast', '-crf', '18',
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
            launcher_args['renderer'] = 'RaytracedLighting'
            launcher_args['minimal_shading_mode'] = 2
        else:
            setattr(launcher_args, 'limit_cpu_threads', 8)
            setattr(launcher_args, 'renderer', 'RaytracedLighting')
            setattr(launcher_args, 'minimal_shading_mode', 2)
    else:
        kwargs['limit_cpu_threads'] = 8
    _original_init(self, launcher_args, **kwargs)
AppLauncher.__init__ = _limited_init
video_recorder.VideoProcessor = ThreeCameraRecorder
sys.argv[0] = 'replay_action_demo'
runpy.run_module('robofinals.applications.replay.entrypoints.replay_action_demo', run_name='__main__')
