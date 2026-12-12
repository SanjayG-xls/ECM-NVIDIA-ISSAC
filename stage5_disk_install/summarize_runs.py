"""Validate recorded frames and report official scoring eligibility for each attempt."""
import json
import h5py
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CAMERAS = ('first_person_camera_rgb', 'left_hand_camera_rgb', 'right_hand_camera_rgb')

def main():
    rows = []
    for directory in sorted((ROOT / '.ecm-local/task5/runs').iterdir()):
        if not directory.is_dir():
            continue
        manifest = json.loads((directory / 'manifest.json').read_text())
        with h5py.File(directory / 'actions.hdf5', 'r', locking=False) as source:
            expected_frames = int(source['data/demo_0'].attrs['num_samples'])
        videos = {}
        for camera in CAMERAS:
            path = directory / f'{camera}.mp4'
            if not path.exists():
                videos[camera] = {'status': 'no frames captured'}
                continue
            result = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                                     '-show_entries', 'stream=nb_read_frames,width,height:format=duration',
                                     '-of', 'json', str(path)], capture_output=True, text=True)
            videos[camera] = json.loads(result.stdout) if result.returncode == 0 else {'error': result.stderr}
            if result.returncode == 0:
                decoded = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-f', 'null', '-'], capture_output=True, text=True)
                videos[camera]['decode_passed'] = decoded.returncode == 0
        metric_path = directory / 'metrics.json'
        process = json.loads(metric_path.read_text()).get('chamber_process', {}) if metric_path.exists() else {}
        points = process.get('points', {})
        stage4 = process.get('stage_scores', {}).get('4. Wiping of the chamber')
        enabled = all(points.get(name, False) for name in (
            '1a_lid_lifted_1cm', '1b_lid_stable_open', '2_part_lifted_1cm', '3_part_in_box_stable',
            '4a_sponge_picked_up', '4b_wipe_wall_x_neg', '4b_wipe_wall_x_pos',
            '4b_wipe_wall_y_neg', '4b_wipe_wall_y_pos', '4b_wipe_floor')) if process else None
        actual_frames = [int(value.get('streams', [{}])[0].get('nb_read_frames', 0)) for value in videos.values()]
        complete = all(count == expected_frames for count in actual_frames)
        row = {'expected_frames': expected_frames, 'video_frame_counts': actual_frames, 'recording_complete': complete, 'directory': str(directory), 'variant': manifest['variant'], 'stage4_score': stage4,
               'task5_enabled': enabled, 'unbox_score': int(points['5a_new_part_lifted_1cm']) if points else None,
               'install_score': int(points['5b_new_part_placed_stable']) if points else None, 'videos': videos}
        (directory / 'verification.json').write_text(json.dumps(row, indent=2)+'\n')
        rows.append(row)
    (ROOT / '.ecm-local/task5/run_summary.json').write_text(json.dumps(rows, indent=2)+'\n')
    lines = ['| Run | Frames per camera | Stage 4 | Task 5 enabled | Unbox | Install |', '|---|---|---|---|---|---|']
    for row in rows:
        lines.append(f"| [{Path(row['directory']).name}]({row['directory']}/verification.json) | {row['video_frame_counts']} / {row['expected_frames']} | {row['stage4_score']} | {row['task5_enabled']} | {row['unbox_score']} | {row['install_score']} |")
    (ROOT / '.ecm-local/task5/run_summary.md').write_text('\n'.join(lines)+'\n')
    for row in rows:
        print(Path(row['directory']).name, 'stage4', row['stage4_score'], 'enabled', row['task5_enabled'],
              'task5', row['unbox_score'], row['install_score'])

if __name__ == '__main__':
    main()
