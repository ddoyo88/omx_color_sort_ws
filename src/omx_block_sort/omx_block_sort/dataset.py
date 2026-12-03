"""에피소드 HDF5 저장/목록 (ACT/ALOHA 형식) + 녹화기.

episode_XXXX.hdf5
  /observations/qpos             (T, 6) float32  팔로워 관절 각도 joint1-5, gripper_joint_1 (rad)
  /observations/qvel             (T, 6) float32
  /observations/images/top       (T, H, W, 3) uint8
  /observations/images/top_depth (T, H, W) uint16 mm
  /observations/images/wrist     (T, H, W, 3) uint8
  /action                        (T, 6) float32  관절 목표 (리더 명령)
  attrs: sim, seed, success, success_mask, colors, fps, cameras, source
"""
import glob
import os
import shutil
import time

import h5py
import numpy as np

from . import scene as S


def save_episode(path, buf, seed, mask, **extra_attrs):
    cameras = list(buf['images'])
    with h5py.File(path, 'w') as f:
        f.attrs.update(sim=True, seed=seed, success=bool(mask.all()),
                       success_mask=mask, colors=S.COLOR_NAMES, fps=S.CTRL_HZ,
                       cameras=cameras, source='scripted_expert',
                       created=time.strftime('%Y-%m-%d %H:%M:%S'))
        f.attrs.update(extra_attrs)
        o = f.create_group('observations')
        o['qpos'] = np.asarray(buf['qpos'], np.float32)
        o['qvel'] = np.asarray(buf['qvel'], np.float32)
        im = o.create_group('images')
        for c in cameras:
            arr = np.asarray(buf['images'][c])
            im.create_dataset(c, data=arr, chunks=(1, *arr.shape[1:]),
                              compression='gzip', compression_opts=4)
        f['action'] = np.asarray(buf['action'], np.float32)


def episode_paths(out):
    return sorted(glob.glob(os.path.join(out, 'episode_*.hdf5')))


def next_index(out):
    idx = [int(os.path.basename(p)[8:12]) for p in episode_paths(out)]
    return 1 + max(idx, default=-1)


def episode_info(path):
    try:
        with h5py.File(path, 'r') as f:
            T = f['action'].shape[0]
            fps = int(f.attrs.get('fps', S.CTRL_HZ))
            mask = np.asarray(f.attrs.get('success_mask', []))
            return {'name': os.path.basename(path)[:-5], 'path': path, 'T': T, 'sec': T / fps,
                    'ok': int(mask.sum()), 'n': len(mask),
                    'source': str(f.attrs.get('source', '?'))}
    except (OSError, KeyError):
        return None


def list_episodes(out):
    return [i for i in (episode_info(p) for p in episode_paths(out)) if i]


def move_to_trash(path):
    trash = os.path.join(os.path.dirname(path), 'trash')
    os.makedirs(trash, exist_ok=True)
    dst = os.path.join(trash, f'{time.strftime("%Y%m%d_%H%M%S")}_{os.path.basename(path)}')
    shutil.move(path, dst)
    return dst


class Recorder:
    """녹화 상태: idle → (countdown) → recording → 저장/버림."""

    def __init__(self, out, source='leader_teleop'):
        self.out = out
        self.source = source
        self.state = 'idle'
        self.countdown_sec = 3
        self.use_countdown = True
        self.auto_new_layout = True
        self.buf = None
        self.cd_ticks = 0
        self.episodes = list_episodes(out)
        self.msg = ''

    @property
    def recording(self):
        return self.state == 'recording'

    @property
    def n_frames(self):
        return len(self.buf['action']) if self.buf else 0

    def start(self):
        if self.state != 'idle':
            return
        if self.use_countdown:
            self.state, self.cd_ticks = 'countdown', self.countdown_sec * S.CTRL_HZ
        else:
            self._begin()

    def _begin(self):
        self.state = 'recording'
        self.buf = {'qpos': [], 'qvel': [], 'action': [], 'images': {}}
        self.msg = '녹화 중'

    def countdown_left(self):
        return int(np.ceil(self.cd_ticks / S.CTRL_HZ)) if self.state == 'countdown' else 0

    def tick(self, obs, cmd):
        """매 제어 주기: env.step 전에 관측(obs)과 이번 명령(cmd)을 기록."""
        if self.state == 'countdown':
            self.cd_ticks -= 1
            if self.cd_ticks <= 0:
                self._begin()
        elif self.state == 'recording':
            b = self.buf
            b['qpos'].append(obs['qpos'])
            b['qvel'].append(obs['qvel'])
            for c, img in obs['images'].items():
                b['images'].setdefault(c, []).append(img)
            b['action'].append(np.array(cmd, dtype=np.float32))

    def save(self, seed, mask):
        """저장하면 True. 카운트다운 중이면 취소."""
        if self.state == 'countdown':
            self.state, self.msg = 'idle', '카운트다운 취소'
            return False
        if self.state != 'recording' or not self.buf['action']:
            self.state = 'idle'
            return False
        os.makedirs(self.out, exist_ok=True)
        path = os.path.join(self.out, f'episode_{next_index(self.out):04d}.hdf5')
        save_episode(path, self.buf, seed, mask, source=self.source)
        info = episode_info(path)
        self.episodes.append(info)
        self.state, self.buf = 'idle', None
        self.msg = f'저장: {info["name"]} ({info["sec"]:.1f}s, 성공 {info["ok"]}/{info["n"]})'
        print(self.msg, path)
        return True

    def discard(self):
        if self.state != 'idle':
            self.msg = '녹화 버림' if self.state == 'recording' else '카운트다운 취소'
        self.state, self.buf = 'idle', None

    def total_sec(self):
        return sum(e['sec'] for e in self.episodes)
