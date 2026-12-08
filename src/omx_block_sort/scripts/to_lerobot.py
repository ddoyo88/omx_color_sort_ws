"""블럭 정리 HDF5 에피소드 → LeRobot 데이터셋 (v3, lerobot 0.7.0).

real_view.py / teleop_leader.py가 저장한 ALOHA형 HDF5를 LeRobot 형식으로 바꾼다.
원본 HDF5는 읽기만 한다 (수정·삭제 없음).

  ~/omx_color_sort_ws/.venv_lerobot/bin/python scripts/to_lerobot.py \
      --src ~/omx_color_sort_ws/datasets/block_sort_real_v2 \
      --out ~/omx_color_sort_ws/datasets/lerobot/block_sort_real_v2

변환 내용 (프레임마다):
  observation.state          = observations/qpos  (팔로워 관절 6개, rad: joint1–5, gripper_joint_1)
  action                     = action             (리더 명령 6개, 같은 순서)
  observation.images.top     = observations/images/top   (240×320 RGB → mp4)
  observation.images.wrist   = observations/images/wrist
  task                       = "Put the <색> block in the <색> box" (에피소드 attrs target_color)

--color-cond: observation.state 뒤에 대상 색 원-핫 4칸(red, yellow, blue, green)을 붙임 (6+4=10).
--full-layouts: 배치 모드 녹화(layout_id)에서 4색이 모두 성공으로 있는 배치만 변환 (check_dataset.py 배치별 요약과 같은 기준).
--highlight: 두 카메라 영상에서 대상 색만 컬러로 남기고 나머지는 흑백 (omx_block_sort/highlight.py).
  출력 이름 뒤에 _hl. 실행 때도 같은 변환을 함 (lerobot_policy.py가 데이터셋 이름의 _hl을 보고 자동 적용).
  색 입력만으로는 모델이 색을 무시했기 때문 (docs/ISSUES.md #1).
  ACT는 문장(task)을 입력으로 쓰지 않으므로, 실행 때 고른 색을 모델에 알려 주는 용도.
  기본 출력 이름: <src 폴더 이름>_color

성공 판정: 블럭 1개 모드는 attrs `success`가 항상 False로 저장되므로(mask.all()) `success_mask[대상 색]`으로 판단.
실패 에피소드는 기본으로 건너뜀 (--keep-failed로 포함).
"""
import argparse
import glob
import os
import shutil
import sys

import h5py
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from omx_block_sort import highlight as HL  # noqa: E402  (numpy·cv2만 씀)
from omx_block_sort import layouts as LY  # noqa: E402  (h5py·numpy만 씀)
from omx_block_sort.layouts import episode_ok  # noqa: E402

COLORS = ('red', 'yellow', 'blue', 'green')
JOINTS = ['joint1', 'joint2', 'joint3', 'joint4', 'joint5', 'gripper_joint_1']
CAMS = ('top', 'wrist')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', default='~/omx_color_sort_ws/datasets/block_sort_real_v2')
    ap.add_argument('--out', default=None, help='기본: ~/omx_color_sort_ws/datasets/lerobot/<src 폴더 이름>')
    ap.add_argument('--repo-id', default=None, help='기본: local/<src 폴더 이름>')
    ap.add_argument('--limit', type=int, default=0, help='앞에서 N개만 (시험용)')
    ap.add_argument('--keep-failed', action='store_true')
    ap.add_argument('--min-motion', type=float, default=0.2,
                    help='팔 관절(1–5) 움직임 범위가 이 값(rad)보다 작은 에피소드는 건너뜀 (실수로 저장한 녹화). 0이면 끔')
    ap.add_argument('--color-cond', action='store_true', help='state에 대상 색 원-핫 4칸 추가 (6+4)')
    ap.add_argument('--full-layouts', action='store_true',
                    help='배치 모드 녹화에서 4색이 모두 있는 배치만 (layout_id 없는 녹화는 뺌)')
    ap.add_argument('--highlight', action='store_true', help='대상 색만 컬러, 나머지 흑백 (이름 뒤 _hl)')
    ap.add_argument('--overwrite', action='store_true', help='--out 폴더가 있으면 지우고 다시 만듦')
    args = ap.parse_args()

    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    src = os.path.expanduser(args.src)
    name = (os.path.basename(os.path.normpath(src)) + ('_color' if args.color_cond else '')
            + ('_hl' if args.highlight else ''))
    out = os.path.expanduser(args.out or f'~/omx_color_sort_ws/datasets/lerobot/{name}')
    repo_id = args.repo_id or f'local/{name}'
    paths = sorted(glob.glob(os.path.join(src, 'episode_*.hdf5')))
    if args.full_layouts:
        groups = LY.read(paths, args.min_motion)
        for line in LY.summary_lines(groups):
            print(line)
        paths = LY.full_layout_paths(paths, args.min_motion)
        print(f'--full-layouts: 녹화 {len(paths)}개 사용', flush=True)
    if args.limit:
        paths = paths[:args.limit]
    if not paths:
        sys.exit(f'에피소드 없음: {src}')
    if os.path.exists(out):
        if not args.overwrite:
            sys.exit(f'이미 있음: {out} (다시 만들려면 --overwrite)')
        shutil.rmtree(out)

    with h5py.File(paths[0]) as f:
        fps = int(f.attrs.get('fps', 30))
        h, w = f['observations/images/top'].shape[1:3]

    features = {
        'observation.state': {'dtype': 'float32', 'shape': (10,) if args.color_cond else (6,),
                              'names': JOINTS + ([f'target_{c}' for c in COLORS] if args.color_cond else [])},
        'action': {'dtype': 'float32', 'shape': (6,), 'names': JOINTS},
    }
    for cam in CAMS:
        features[f'observation.images.{cam}'] = {'dtype': 'video', 'shape': (h, w, 3),
                                                 'names': ['height', 'width', 'channels']}

    ds = LeRobotDataset.create(repo_id=repo_id, fps=fps, features=features, root=out,
                               robot_type='omx_f', use_videos=True)
    used, skipped = 0, []
    for i, p in enumerate(paths):
        with h5py.File(p) as f:
            attrs = dict(f.attrs)
            if not args.keep_failed and not episode_ok(attrs):
                skipped.append(os.path.basename(p))
                continue
            color = attrs.get('target_color', '') or 'all'
            task = (f'Put the {color} block in the {color} box' if color in COLORS
                    else 'Put each block in the box of the same color')
            qpos = f['observations/qpos'][:].astype(np.float32)
            if args.min_motion > 0 and np.ptp(qpos[:, :5], 0).max() < args.min_motion:
                skipped.append(os.path.basename(p) + '(움직임 없음)')
                continue
            if args.color_cond:
                if color not in COLORS:
                    sys.exit(f'--color-cond: 대상 색 없음 ({os.path.basename(p)})')
                onehot = np.zeros((len(qpos), len(COLORS)), np.float32)
                onehot[:, COLORS.index(color)] = 1
                qpos = np.concatenate([qpos, onehot], 1)
            act = f['action'][:].astype(np.float32)
            imgs = {c: f[f'observations/images/{c}'][:] for c in CAMS}
            if args.highlight:
                if color not in COLORS:
                    sys.exit(f'--highlight: 대상 색 없음 ({os.path.basename(p)})')
                imgs = {c: HL.apply_seq(v, color) for c, v in imgs.items()}
        for t in range(len(act)):
            frame = {'observation.state': qpos[t], 'action': act[t], 'task': task}
            for c in CAMS:
                frame[f'observation.images.{c}'] = imgs[c][t]
            ds.add_frame(frame)
        ds.save_episode()
        used += 1
        print(f'[{i + 1}/{len(paths)}] {os.path.basename(p)} {color} {len(act)} frames', flush=True)
    ds.finalize()
    print(f'완료: {used}개 에피소드 → {out} (repo_id {repo_id}), 건너뜀 {len(skipped)}개 {skipped}')


if __name__ == '__main__':
    main()
