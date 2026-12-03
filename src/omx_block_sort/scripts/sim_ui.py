#!/usr/bin/env python3
"""블럭 정리 시뮬레이션 + 카메라 상태 UI.

  python scripts/sim_ui.py [--seed 0] [--no-viewer]

창 2개:
  - MuJoCo 3D 뷰어 (마우스로 시점 조작)
  - "Block Sort - Cameras": 상단 RGB / 상단 깊이 / 손목 / 관찰용 + 상태 패널
키 (카메라 창에서): space 일시정지, n 다음 에피소드, s 스냅샷 저장, q/ESC 종료
"""
import argparse
import os
import sys
import time

import cv2
import mujoco
import mujoco.viewer
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from omx_block_sort import scene as S  # noqa: E402
from omx_block_sort.env import BlockSortEnv  # noqa: E402
from omx_block_sort.expert import ScriptedExpert  # noqa: E402
from replay_episode import depth_to_color  # noqa: E402

W, H = 400, 300
WIN = 'Block Sort - Cameras'
COLOR_BGR = {c: tuple(int(255 * v) for v in reversed(S.COLORS[c][:3])) for c in S.COLOR_NAMES}


def label(img, text, sub=None):
    cv2.rectangle(img, (0, 0), (img.shape[1], 22), (30, 30, 30), -1)
    cv2.putText(img, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    if sub:
        cv2.putText(img, sub, (img.shape[1] - 8 - 7 * len(sub), 16), cv2.FONT_HERSHEY_SIMPLEX,
                    0.42, (180, 220, 255), 1, cv2.LINE_AA)
    return img


def status_panel(env, seed, step, paused, fps, action):
    p = np.full((150, 2 * W, 3), 245, np.uint8)
    q = env.data.qpos[env.state_qadr]
    put = lambda t, x, y, c=(30, 30, 30), s=0.5: cv2.putText(  # noqa: E731
        p, t, (x, y), cv2.FONT_HERSHEY_SIMPLEX, s, c, 1, cv2.LINE_AA)
    put(f'episode seed {seed}   step {step}   t={step / S.CTRL_HZ:5.1f}s   '
        f'{fps:4.1f} fps   {"PAUSED" if paused else "running"}', 10, 22)
    names = ['j1', 'j2', 'j3', 'j4', 'j5', 'grip']
    for i, n in enumerate(names):
        x = 10 + i * 130
        put(f'{n}', x, 50, (90, 90, 90))
        put(f'{q[i]:+.2f}', x + 34, 50)
        put(f'cmd {action[i]:+.2f}', x, 70, (120, 120, 120), 0.42)
        # 막대: 현재값
        v = np.clip((q[i] + np.pi) / (2 * np.pi), 0, 1) if i < 5 else np.clip(q[i] / 1.0, 0, 1)
        cv2.rectangle(p, (x, 78), (x + 110, 86), (210, 210, 210), -1)
        cv2.rectangle(p, (x, 78), (x + int(110 * v), 86), (90, 140, 230), -1)
    put('blocks in bin:', 10, 118, (90, 90, 90))
    for i, (c, ok) in enumerate(zip(S.COLOR_NAMES, env.success_mask())):
        x = 140 + i * 150
        cv2.rectangle(p, (x, 104), (x + 18, 122), COLOR_BGR[c], -1)
        put(f'{c} {"OK" if ok else "-"}', x + 26, 118, (20, 150, 40) if ok else (90, 90, 90))
    put('space: pause   n: next episode   s: snapshot   q: quit', 10, 142, (140, 140, 140), 0.42)
    return p


def compose(env, seed, step, paused, fps, action):
    top = cv2.cvtColor(env.render('top', W, H), cv2.COLOR_RGB2BGR)
    depth_mm = env.render_depth('top', W, H)
    depth = depth_to_color(depth_mm)
    wrist = cv2.cvtColor(env.render('wrist', W, H), cv2.COLOR_RGB2BGR)
    front = cv2.cvtColor(env.render('front', W, H), cv2.COLOR_RGB2BGR)
    valid = depth_mm[depth_mm > 0]
    dsub = f'{valid.min()}-{valid.max()} mm' if valid.size else 'no data'
    grid = np.vstack([
        np.hstack([label(top, 'top RGB (D435-like)'), label(depth, 'top depth', dsub)]),
        np.hstack([label(wrist, 'wrist'), label(front, 'front (viewer only)')]),
    ])
    return np.vstack([grid, status_panel(env, seed, step, paused, fps, action)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--no-viewer', action='store_true')
    args = ap.parse_args()

    env = BlockSortEnv(cameras=('top', 'wrist', 'front'))
    viewer = None if args.no_viewer else mujoco.viewer.launch_passive(env.model, env.data)
    cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
    seed, quit_ = args.seed, False
    snap_dir = os.path.expanduser('~/omx_logan_ws/outputs/snapshots')

    while not quit_:
        env.reset(seed)
        actions = ScriptedExpert(env).actions()
        a, step, paused, fps, t_last = S.HOME_Q.copy(), 0, False, 0.0, time.time()
        while True:
            t0 = time.time()
            if not paused:
                a = next(actions, None)
                if a is None:
                    break
                if viewer is not None:
                    with viewer.lock():
                        env.step(a)
                else:
                    env.step(a)
                step += 1
            if viewer is not None:
                if not viewer.is_running():
                    quit_ = True
                    break
                viewer.sync()
            fps = 0.9 * fps + 0.1 / max(time.time() - t_last, 1e-6)
            t_last = time.time()
            frame = compose(env, seed, step, paused, fps, a)
            cv2.imshow(WIN, frame)
            wait = max(1, int(1000 * (1.0 / S.CTRL_HZ - (time.time() - t0))))
            k = cv2.waitKey(wait) & 0xFF
            if k in (ord('q'), 27) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                quit_ = True
                break
            if k == ord(' '):
                paused = not paused
            if k == ord('n'):
                break
            if k == ord('s'):
                os.makedirs(snap_dir, exist_ok=True)
                path = os.path.join(snap_dir, f'seed{seed}_step{step}.png')
                cv2.imwrite(path, frame)
                print('snapshot', path)
        print(f'seed {seed}: success={env.success_mask().astype(int)}')
        seed += 1
    if viewer is not None:
        viewer.close()
    cv2.destroyAllWindows()
    env.close()


if __name__ == '__main__':
    main()
