# omx_logan_ws — OMX 색 블럭 정리 (모방학습)

ROBOTIS OpenMANIPULATOR **OMX-F**(팔로워) + **OMX-L**(리더) + USB 카메라 2대로 색 블럭(빨·노·파·초)을 같은 색 상자에 넣는 개인 프로젝트.
MuJoCo 시뮬에서 작업·데이터 형식을 검증한 뒤, 실제 로봇에서 리더로 시연을 모아 **경량 ACT**(Action Chunking Transformer)를 CPU로 학습·실행한다.

환경: Ubuntu 24.04 · ROS 2 Jazzy · Python venv(MuJoCo, PyTorch CPU, OpenCV) · ROBOTIS `~/omx_ws` 위에 오버레이 (원본 수정 없음)

## 흐름
```
리더로 시연 녹화 ──► HDF5 (영상 2개 + 관절 + 명령, 30 Hz) ──► 경량 ACT 학습 ──► 정책 실행 (실제 / 시뮬)
  real_view.py           datasets/block_sort_real          train_ui.py        policy_run.py
  teleop_leader.py (시뮬)  datasets/block_sort_teleop
```

## 패키지
| 경로 | 내용 |
|---|---|
| [`src/omx_block_sort`](src/omx_block_sort/README.md) | **블럭 정리** 본체: MuJoCo 씬·IK 전문가, 시뮬/실제 녹화 UI, 경량 ACT 학습 UI, 정책 실행 UI, 팔로워 중계 launch (순수 Python, colcon 빌드 제외) |
| `src/omx_mujoco` | OMX-F MuJoCo + ros2_control (Gazebo와 같은 컨트롤러) |

## 진행 상황 (2026-12-05)
- 시뮬: 스크립트 전문가 40/40 에피소드 성공, 리더(가짜 포함) 텔레오퍼레이션 녹화, 커버리지 히트맵
- 실제: 리더→속도 제한→팔로워 중계 녹화, 색별 시연 20개 수집 → 첫 학습 모델(검증 L1 0.175)
- 다음: 실제 로봇에서 정책 실행·성공률 측정 → 데이터 추가 수집·재학습

자세한 실행 방법·데이터 형식·설계 메모는 [src/omx_block_sort/README.md](src/omx_block_sort/README.md).

> 데이터셋(`datasets/`), 학습된 모델(`models/`), 실행 녹화(`rollouts/`)는 용량 때문에 저장소에 넣지 않음.
