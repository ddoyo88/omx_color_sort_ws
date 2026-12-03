#!/usr/bin/env python3
"""스크립트 전문가로 시연 에피소드를 수집해 HDF5(ACT/ALOHA 형식)로 저장.

  python scripts/collect_demos.py --episodes 50 --out ../../datasets/block_sort_sim

episode_XXXX.hdf5
  /observations/qpos           (T, 6)  float32   joint1-5, gripper_joint_1 (rad)
  /observations/qvel           (T, 6)  float32
  /observations/images/<cam>   (T, H, W, 3) uint8  (gzip)
  /observations/images/top_depth (T, H, W) uint16 [mm] (gzip, 0 = 무효)
  /action                      (T, 6)  float32   관절 위치 목표 (리더 팔 관절값과 같은 의미)
  attrs: sim, seed, success, success_mask, colors, fps, cameras
"""
import argparse
import os
import sys
import time

import h5py
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from omx_block_sort import scene as S  # noqa: E402
from omx_block_sort.env import BlockSortEnv  # noqa: E402
from omx_block_sort.expert import ScriptedExpert  # noqa: E402


def run_episode(env, seed, noise, speed_range):
    rng = np.random.default_rng(seed)
    obs = env.reset(seed)
    expert = ScriptedExpert(env, noise=noise, speed=rng.uniform(*speed_range), rng=rng)
    buf = {'qpos': [], 'qvel': [], 'action': [], 'images': {c: [] for c in obs['images']}}
    for a in expert.actions():
        buf['qpos'].append(obs['qpos'])
        buf['qvel'].append(obs['qvel'])
        for c, img in obs['images'].items():
            buf['images'][c].append(img)
        buf['action'].append(a)
        obs = env.step(a)
    return buf, env.success_mask()


def save(path, buf, seed, mask, **extra_attrs):
    cameras = list(buf['images'])
    with h5py.File(path, 'w') as f:
        f.attrs.update(sim=True, seed=seed, success=bool(mask.all()),
                       success_mask=mask, colors=S.COLOR_NAMES, fps=S.CTRL_HZ,
                       cameras=list(cameras), source='scripted_expert')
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--episodes', type=int, default=10)
    ap.add_argument('--out', default=os.path.expanduser('~/omx_logan_ws/datasets/block_sort_sim'))
    ap.add_argument('--start-seed', type=int, default=0)
    ap.add_argument('--cameras', default='top,wrist')
    ap.add_argument('--depth', default='top', help="깊이 기록 카메라 (빈 문자열=없음)")
    ap.add_argument('--width', type=int, default=320)
    ap.add_argument('--height', type=int, default=240)
    ap.add_argument('--noise', type=float, default=0.002, help='목표 위치 노이즈 (m)')
    ap.add_argument('--speed', type=float, nargs=2, default=(0.85, 1.15), help='속도 배율 범위')
    ap.add_argument('--keep-failed', action='store_true')
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    env = BlockSortEnv(cameras=args.cameras.split(','), width=args.width, height=args.height,
                       depth_cameras=[c for c in args.depth.split(',') if c])
    saved, seed = 0, args.start_seed
    while saved < args.episodes:
        t0 = time.time()
        try:
            buf, mask = run_episode(env, seed, args.noise, args.speed)
        except RuntimeError as e:      # IK 실패 등
            print(f'seed {seed}: skip ({e})')
            seed += 1
            continue
        ok = bool(mask.all())
        if ok or args.keep_failed:
            path = os.path.join(args.out, f'episode_{saved:04d}.hdf5')
            save(path, buf, seed, mask)
            saved += 1
        print(f'seed {seed}: T={len(buf["action"])} success={mask.astype(int)} '
              f'{"saved" if ok or args.keep_failed else "dropped"} ({time.time() - t0:.1f}s)')
        seed += 1
    env.close()
    print(f'{saved} episodes → {args.out}')


if __name__ == '__main__':
    main()
