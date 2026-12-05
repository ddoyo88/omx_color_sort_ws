#!/usr/bin/env python3
"""실제 로봇 보기: 상단·손목 USB 카메라 영상 + 리더/팔로워 관절값.

준비:
  터미널 1 (리더):   ros2 launch open_manipulator_bringup omx_l_leader_ai.launch.py port_name:=<리더 포트>
  터미널 2 (팔로워): ros2 launch open_manipulator_bringup omx_f_follower_ai.launch.py port_name:=<팔로워 포트>
    → 팔로워의 arm_controller가 /leader/joint_trajectory를 직접 받아 리더를 따라간다
실행:
  source /opt/ros/jazzy/setup.bash
  ~/omx_logan_ws/.venv/bin/python scripts/real_view.py

카메라는 /dev/v4l/by-id 이름으로 찾는다 (USB 꽂는 순서가 바뀌어도 같은 카메라).
키: s 스냅샷, q 종료
"""
import argparse
import glob
import os
import sys
import threading
import time

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from omx_block_sort.ui import Canvas, window_closed  # noqa: E402

JOINTS = ('joint1', 'joint2', 'joint3', 'joint4', 'joint5', 'gripper_joint_1')
WIN = 'Block Sort - Real Robot'
W, H = 640, 480
PANEL_H = 190
STALE_SEC = 0.5


def find_cam(pattern):
    """by-id 이름 일부로 video-index0 장치 경로를 찾는다. 숫자면 /dev/videoN."""
    if pattern.isdigit():
        return f'/dev/video{pattern}'
    hits = sorted(glob.glob(f'/dev/v4l/by-id/*{pattern}*-video-index0'))
    return hits[0] if hits else None


class Camera:
    """백그라운드 스레드에서 계속 읽어 최신 프레임만 보관 (버퍼 지연 방지)."""

    def __init__(self, path):
        self.path, self.frame, self.stamp, self.fps = path, None, 0.0, 0.0
        self.lock = threading.Lock()
        self.cap = cv2.VideoCapture(path, cv2.CAP_V4L2) if path else None
        if self.cap is not None and self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, W)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, H)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        n, t0 = 0, time.time()
        while self.running and self.cap is not None and self.cap.isOpened():
            ok, f = self.cap.read()
            if not ok:
                time.sleep(0.05)
                continue
            n += 1
            now = time.time()
            if now - t0 >= 1.0:
                self.fps, n, t0 = n / (now - t0), 0, now
            with self.lock:
                self.frame, self.stamp = cv2.cvtColor(f, cv2.COLOR_BGR2RGB), now

    def latest(self):
        with self.lock:
            return self.frame, self.stamp

    def close(self):
        self.running = False
        if self.cap is not None:
            self.cap.release()


class RobotListener(Node):
    def __init__(self, leader_topic, follower_topic):
        super().__init__('block_sort_real_view')
        self.lock = threading.Lock()
        self.leader, self.leader_t = None, 0.0
        self.follower, self.follower_t = None, 0.0
        self.create_subscription(JointTrajectory, leader_topic, self._on_leader, 10)
        self.create_subscription(JointState, follower_topic, self._on_follower, qos_profile_sensor_data)

    def _on_leader(self, msg):
        if not msg.points:
            return
        m = dict(zip(msg.joint_names, msg.points[-1].positions))
        if all(j in m for j in JOINTS):
            with self.lock:
                self.leader, self.leader_t = np.array([m[j] for j in JOINTS]), time.time()

    def _on_follower(self, msg):
        m = dict(zip(msg.name, msg.position))
        if all(j in m for j in JOINTS):
            with self.lock:
                self.follower, self.follower_t = np.array([m[j] for j in JOINTS]), time.time()

    def snapshot(self):
        with self.lock:
            return self.leader, self.leader_t, self.follower, self.follower_t


def tile(cam, title):
    frame, stamp = cam.latest()
    if frame is None:
        img = np.full((H, W, 3), 40, np.uint8)
        c = Canvas(img)
        c.text(f'카메라 없음: {cam.path}', W // 2, H // 2, 16, (255, 120, 120), anchor='mm')
        img = c.array()
    else:
        img = frame if frame.shape[:2] == (H, W) else cv2.resize(frame, (W, H))
    c = Canvas(img.copy())
    c.rect(0, 0, W, 22, fill=(30, 30, 30))
    c.text(title, 6, 11, 13, (255, 255, 255), anchor='lm')
    sub = f'{cam.fps:4.1f} fps' if frame is not None and time.time() - stamp < 1.0 else '신호 없음'
    c.text(sub, W - 6, 11, 12, (180, 220, 255), anchor='rm')
    return c.array()


def panel(listener):
    leader, lt, follower, ft = listener.snapshot()
    now = time.time()
    c = Canvas(np.full((PANEL_H, 2 * W, 3), 245, np.uint8))
    l_ok = leader is not None and now - lt < STALE_SEC
    f_ok = follower is not None and now - ft < STALE_SEC
    c.text('리더', 12, 14, 14, (20, 120, 40) if l_ok else (200, 40, 40), bold=True, anchor='lm')
    c.text('연결됨' if l_ok else '신호 없음', 52, 14, 13, (60, 60, 60), anchor='lm')
    c.text('팔로워', 160, 14, 14, (20, 120, 40) if f_ok else (200, 40, 40), bold=True, anchor='lm')
    c.text('연결됨' if f_ok else '신호 없음', 214, 14, 13, (60, 60, 60), anchor='lm')
    c.text('s 스냅샷   q 종료', 2 * W - 12, 14, 13, (90, 90, 90), anchor='rm')

    x0, colw, y0, rowh = 12, 200, 40, 28
    c.text('관절 (rad)', x0, y0, 13, (90, 90, 90), anchor='lm')
    for i, name in enumerate(('리더 명령', '팔로워 실제', '차이')):
        c.text(name, x0, y0 + rowh * (i + 1), 13, (40, 40, 40), bold=True, anchor='lm')
    for k, j in enumerate(JOINTS):
        x = x0 + 110 + k * colw * 0.95
        c.text('gripper' if j.startswith('gripper') else j, x, y0, 13, (90, 90, 90), anchor='lm')
        if leader is not None:
            c.text(f'{leader[k]:+.3f}', x, y0 + rowh, 14, (30, 30, 30), anchor='lm')
        if follower is not None:
            c.text(f'{follower[k]:+.3f}', x, y0 + 2 * rowh, 14, (30, 30, 30), anchor='lm')
        if leader is not None and follower is not None:
            e = leader[k] - follower[k]
            col = (200, 40, 40) if abs(e) > 0.2 else (200, 130, 0) if abs(e) > 0.05 else (20, 120, 40)
            c.text(f'{e:+.3f}', x, y0 + 3 * rowh, 14, col, bold=True, anchor='lm')
    c.text('차이: 초록 < 0.05 · 주황 < 0.2 · 빨강 ≥ 0.2 rad (움직이는 중에는 지연 때문에 커질 수 있음)',
           x0, PANEL_H - 18, 12, (110, 110, 110), anchor='lm')
    return c.array()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--top', default='SNAP_U2', help='상단 카메라 by-id 이름 일부 또는 video 번호')
    ap.add_argument('--wrist', default='Innomaker', help='손목 카메라 by-id 이름 일부 또는 video 번호')
    ap.add_argument('--leader-topic', default='/leader/joint_trajectory')
    ap.add_argument('--follower-topic', default='/joint_states')
    ap.add_argument('--out', default=os.path.expanduser('~/omx_logan_ws/snapshots'))
    args = ap.parse_args()

    cams = {'top': Camera(find_cam(args.top)), 'wrist': Camera(find_cam(args.wrist))}
    for k, cam in cams.items():
        print(f'[real_view] {k}: {cam.path}')

    rclpy.init()
    listener = RobotListener(args.leader_topic, args.follower_topic)
    threading.Thread(target=rclpy.spin, args=(listener,), daemon=True).start()

    cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
    try:
        while True:
            top = tile(cams['top'], '상단 카메라 (실제)')
            wrist = tile(cams['wrist'], '손목 카메라 (실제)')
            frame = np.vstack([np.hstack([top, wrist]), panel(listener)])
            cv2.imshow(WIN, cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
            key = cv2.waitKey(30) & 0xFF
            if key == ord('q') or window_closed(WIN):
                break
            if key == ord('s'):
                os.makedirs(args.out, exist_ok=True)
                path = os.path.join(args.out, time.strftime('real_%Y%m%d_%H%M%S.png'))
                cv2.imwrite(path, cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
                print(f'[real_view] 스냅샷: {path}')
    finally:
        for cam in cams.values():
            cam.close()
        cv2.destroyAllWindows()
        listener.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
