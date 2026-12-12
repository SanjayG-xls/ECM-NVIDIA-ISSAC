"""Diagnostic seating correction derived from measured isolated replay pose."""
import json
from pathlib import Path
import h5py
import numpy as np
from scipy.spatial.transform import Rotation
from stage5_disk_install.prepare_trials import descent
ROOT=Path(__file__).resolve().parents[1]
r=Path((ROOT/'.ecm-local/task5/isolated-slow-launch.log').read_text().splitlines()[0])
rows=[json.loads(s) for s in (r/'telemetry.jsonl').read_text().splitlines()]
d=next(x for x in rows if x['frame']==670)
with h5py.File(ROOT/'.ecm-local/demo/organizer-full-reference.hdf5') as source:
 original=source['data/demo_0']; base=original['states/articulation/robot/root_pose'][3550]; target=np.median(original['states/rigid_object/Chamber002/root_pose'][25:50,:3],axis=0)
rb=Rotation.from_quat(base[3:]); rd=Rotation.from_quat(d['disk_quaternion_wxyz']); yaw=rd.as_euler('xyz')[2]; turn=Rotation.from_euler('z',yaw)*rd.inv();pd=np.array(d['replacement_position_m'])
source_path=ROOT/'.ecm-local/task5/isolated-variants/slow-seat/actions.hdf5';outpath=ROOT/'.ecm-local/task5/isolated-fine/actions.hdf5';outpath.parent.mkdir(parents=True,exist_ok=True)
with h5py.File(source_path) as source, h5py.File(outpath,'x') as out:
 demo=source['data/demo_0'];a=demo['actions'][:];last=a[683].copy();pg=rb.apply(last[7:10])+base[:3];goal=last.copy();goal[7:10]=rb.inv().apply(target+turn.apply(pg-pd)-base[:3]);goal[10:14]=(rb.inv()*turn*rb*Rotation.from_quat(last[10:14])).as_quat();correct=descent(last,goal,150);hold=np.repeat(goal[None],100,axis=0);release=goal.copy();release[15]=1;up=release.copy();up[9]+=.18;retract=descent(release,up,100);retract[:,15]=1;actions=np.concatenate((a[:684],correct,hold,np.repeat(release[None],100,axis=0),retract,np.repeat(up[None],100,axis=0)))
 out.attrs.update(source.attrs);data=out.create_group('data');data.attrs.update(source['data'].attrs);data.attrs['total']=len(actions);episode=data.create_group('demo_0');episode.attrs['num_samples']=len(actions);demo.copy('initial_state',episode);episode.create_dataset('actions',data=actions)
print(outpath,'diagnostic correction',goal[7:14].tolist())
