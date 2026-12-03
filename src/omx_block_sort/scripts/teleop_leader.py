#!/usr/bin/env python3
"""OMX-L 리더 팔로 시뮬레이션 팔로워를 조종하고 시연을 녹화한다.

준비 (터미널 1, 리더 연결):
  ros2 launch open_manipulator_bringup omx_l_leader_ai.launch.py port_name:=/dev/ttyACM0
실행 (터미널 2):
  source /opt/ros/jazzy/setup.bash
  ~/omx_logan_ws/.venv/bin/python scripts/teleop_leader.py

리더 → /leader/joint_trajectory (6개: joint1-5, gripper_joint_1, 그리퍼 반전 적용된 팔로워 목표값)
→ 속도 제한 → 시뮬 팔로워 ctrl. 녹화 시 이 ctrl이 action으로 저장된다 (collect_demos.py와 같은 HDF5 형식).

키 (카메라 창): r 녹화 시작/저장, d 녹화 버리기, n 새 배치(새 seed), space 일시정지, s 스냅샷, q 종료
"""
import argparse
import glob
import os
import sys
import threading
import time

import cv2
import mujoco
import mujoco.viewer
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from collect_demos import save  # noqa: E402
from omx_block_sort import scene as S  # noqa: E402
from omx_block_sort.env import BlockSortEnv  # noqa: E402
from omx_block_sort.ui import compose  # noqa: E402

JOINTS = (*S.ARM_JOINTS, S.GRIPPER_JOINT)
WIN = 'Block Sort - Leader Teleop'
HINTS = 'r: record/save   d: discard   n: new layout   space: pause   s: snapshot   q: quit'
STALE_SEC = 0.5


class LeaderListener(Node):
    """리더 관절값 수신. JointTrajectory(기본) 또는 JointState(그리퍼 부호 반전 필요)."""

    def __init__(self, topic, use_joint_states):
        super().__init__('block_sort_leader_listener')
        self.lock = threading.Lock()
        self.pos, self.stamp, self.count = None, 0.0, 0
        self.use_js = use_joint_states
        if use_joint_states:
            self.create_subscription(JointState, topic, self._on_js, qos_profile_sensor_data)
        else:
            self.create_subscription(JointTrajectory, topic, self._on_traj, 10)

    def _store(self, names, values, grip_sign):
        idx = {n: i for i, n in enumerate(names)}
        if not all(j in idx for j in JOINTS):
            return
        q = np.array([values[idx[j]] for j in JOINTS], dtype=float)
        q[5] *= grip_sign
        with self.lock:
            self.pos, self.stamp = q, time.time()
            self.count += 1

    def _on_traj(self, msg):
        if msg.points:
            self._store(msg.joint_names, msg.points[0].positions, 1.0)

    def _on_js(self, msg):
        self._store(msg.name, msg.position, -1.0)

    def latest(self):
        with self.lock:
            return (None if self.pos is None else self.pos.copy()), self.stamp, self.count


def next_index(out):
    files = glob.glob(os.path.join(out, 'episode_*.hdf5'))
    return 1 + max((int(os.path.basename(f)[8:12]) for f in files), default=-1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--topic', default='/leader/joint_trajectory')
    ap.add_argument('--joint-states', action='store_true',
                    help='JointState 토픽 사용 (예: /leader/joint_states, 그리퍼 부호 반전)')
    ap.add_argument('--seed', type=int, default=1000)
    ap.add_argument('--out', default=os.path.expanduser('~/omx_logan_ws/datasets/block_sort_teleop'))
    ap.add_argument('--grip-scale', type=float, default=1.0, help='리더 그리퍼 → 시뮬 그리퍼 배율')
    ap.add_argument('--grip-offset', type=float, default=0.0)
    ap.add_argument('--max-vel', type=float, default=2.0, help='관절 명령 최대 속도 rad/s (안전/동기화)')
    ap.add_argument('--no-viewer', action='store_true', help='MuJoCo 3D 창 끄기 (더 가벼움)')
    ap.add_argument('--ui-every', type=int, default=2, help='카메라 UI 갱신 주기 (틱)')
    ap.add_argument('--headless', action='store_true', help='창 없이 (테스트용)')
    ap.add_argument('--auto-record', action='store_true',
                    help='리더 연결되면 자동 녹화, 4개 성공 또는 리더 끊김 시 저장 후 종료 (테스트용)')
    args = ap.parse_args()

    rclpy.init()
    node = LeaderListener(args.topic, args.joint_states)
    threading.Thread(target=rclpy.spin, args=(node,), daemon=True).start()

    env = BlockSortEnv(cameras=('top', 'wrist'))
    viewer = None
    if not (args.no_viewer or args.headless):
        viewer = mujoco.viewer.launch_passive(env.model, env.data)
    if not args.headless:
        cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)

    seed = args.seed
    obs = env.reset(seed)
    cmd = S.HOME_Q.copy()
    max_d = args.max_vel / S.CTRL_HZ
    rec, buf, paused, quit_ = False, None, False, False
    saved_total, done_hold, tick, frame = 0, 0, 0, None
    loop_ms = 0.0
    print(f'리더 토픽 대기: {args.topic}  (ROS_DOMAIN_ID={os.environ.get("ROS_DOMAIN_ID", "0")})')

    def start_rec():
        return {'qpos': [], 'qvel': [], 'action': [], 'images': {}}

    def finish_rec(keep):
        nonlocal rec, buf, saved_total
        if rec and keep and buf['action']:
            os.makedirs(args.out, exist_ok=True)
            path = os.path.join(args.out, f'episode_{next_index(args.out):04d}.hdf5')
            mask = env.success_mask()
            save(path, buf, seed, mask, source='leader_teleop', sim=True)
            saved_total += 1
            print(f'저장: {path}  T={len(buf["action"])}  success={mask.astype(int)}')
        elif rec:
            print('녹화 버림')
        rec, buf = False, None

    while not quit_:
        t0 = time.time()
        leader, stamp, count = node.latest()
        connected = leader is not None and (time.time() - stamp) < STALE_SEC

        if not paused:
            if connected:
                target = leader.copy()
                target[5] = target[5] * args.grip_scale + args.grip_offset
                target[5] = np.clip(target[5], 0.0, 1.0)
                cmd = cmd + np.clip(target - cmd, -max_d, max_d)     # 속도 제한
            if rec:
                buf['qpos'].append(obs['qpos'])
                buf['qvel'].append(obs['qvel'])
                for c, img in obs['images'].items():
                    buf['images'].setdefault(c, []).append(img)
                buf['action'].append(cmd.copy())
            if viewer is not None:
                with viewer.lock():
                    obs = env.step(cmd)
            else:
                obs = env.step(cmd)

        # --- 자동 녹화 (테스트용) ---
        if args.auto_record:
            if connected and not rec and saved_total == 0:
                rec, buf = True, start_rec()
                print('자동 녹화 시작')
            if rec and env.success_mask().all():
                done_hold += 1
            if rec and (done_hold > S.CTRL_HZ or (not connected and count > 0)):
                finish_rec(True)
                quit_ = True

        # --- 화면 ---
        if viewer is not None:
            if not viewer.is_running():
                break
            viewer.sync()
        if not args.headless:
            lag = time.time() - stamp if leader is not None else float('inf')
            link = f'leader OK ({lag * 1000:.0f} ms)' if connected else (
                'leader LOST' if leader is not None else 'waiting for leader...')
            n_rec = len(buf['action']) if rec else 0
            header = f'TELEOP  seed {seed}   {link}   saved {saved_total}'
            if rec:
                header += f'   rec {n_rec / S.CTRL_HZ:4.1f}s'
            badge = ('REC' if rec else ('ALL DONE' if env.success_mask().all() else None))
            badge = (badge, (40, 40, 220) if rec else (40, 150, 40)) if badge else None
            if not connected:
                badge = ('NO LEADER', (60, 60, 60))
            header += f'   loop {loop_ms:4.1f}ms'
            if tick % args.ui_every == 0 or frame is None:   # UI는 15 Hz, 제어·녹화는 30 Hz
                frame = compose(env, header, cmd, HINTS, badge, images=obs['images'])
                cv2.imshow(WIN, frame)
            tick += 1
            loop_ms = 0.9 * loop_ms + 100 * (time.time() - t0)
            wait = max(1, int(1000 * (1.0 / S.CTRL_HZ - (time.time() - t0))))
            k = cv2.waitKey(wait) & 0xFF
            if k in (ord('q'), 27) or cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                finish_rec(True)
                break
            if k == ord(' '):
                paused = not paused
            elif k == ord('r'):
                if rec:
                    finish_rec(True)
                else:
                    rec, buf = True, start_rec()
                    print('녹화 시작')
            elif k == ord('d'):
                finish_rec(False)
            elif k == ord('n'):
                finish_rec(True)
                seed += 1
                obs = env.reset(seed)
                cmd = env.data.qpos[env.state_qadr].copy()
            elif k == ord('s'):
                d = os.path.expanduser('~/omx_logan_ws/outputs/snapshots')
                os.makedirs(d, exist_ok=True)
                cv2.imwrite(os.path.join(d, f'teleop_seed{seed}_{int(time.time())}.png'), frame)
        else:
            time.sleep(max(0.0, 1.0 / S.CTRL_HZ - (time.time() - t0)))

    if viewer is not None:
        viewer.close()
    if not args.headless:
        cv2.destroyAllWindows()
    env.close()
    node.destroy_node()
    rclpy.shutdown()
    print(f'총 {saved_total} 에피소드 저장 → {args.out}')


if __name__ == '__main__':
    main()
