#!/usr/bin/env python3
"""HDF5 에피소드를 mp4로 변환해 확인 (카메라 이미지 + 관절값 요약).

  python scripts/replay_episode.py datasets/block_sort_sim/episode_0000.hdf5
"""
import argparse

import h5py
import imageio
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('episode')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    with h5py.File(args.episode, 'r') as f:
        cams = list(f['observations/images'])
        frames = np.concatenate([f[f'observations/images/{c}'][:] for c in cams], axis=2)
        fps = int(f.attrs['fps'])
        print(f'T={len(frames)} cams={cams} success={f.attrs["success_mask"]} seed={f.attrs["seed"]}')
        print('action min', f['action'][:].min(0).round(2), 'max', f['action'][:].max(0).round(2))
    out = args.out or args.episode.replace('.hdf5', '.mp4')
    imageio.mimsave(out, list(frames), fps=fps, macro_block_size=1)
    print('saved', out)


if __name__ == '__main__':
    main()
