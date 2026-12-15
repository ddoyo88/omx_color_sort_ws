# omx_color_sort_ws — OMX 색 블럭 정리 (모방학습)

> 이 README는 로보틱스 실전 프로젝트 문서화 가이드의 6대 목차(요약·시연 → 아키텍처 → 환경 → 설치 → 실행 → 문제 해결) 순서로 정리되어 있습니다. 설계·검증·의사결정 기록은 [docs/README.md](docs/README.md)에서 분류별로 찾을 수 있습니다.

## 1. 한 줄 요약 & 시연

![실물 시연: "빨강" 지시 → 위 카메라 · 모델 입력(고른 색만 컬러) · 손목 카메라 (10초)](docs/assets/demo_real_red.gif)

ROBOTIS OpenMANIPULATOR **OMX-F**(팔로워) + **OMX-L**(리더) + USB 카메라 2대로 색 블럭(빨·노·파·초)을 같은 색 상자에 넣는 개인 프로젝트.
MuJoCo 시뮬에서 작업·데이터 형식을 검증한 뒤, 실제 로봇에서 리더로 시연을 모아 **경량 ACT**(Action Chunking Transformer)를 CPU로 학습·실행한다.

### 진행 상황 (2026-12-11)
- 시뮬: 스크립트 전문가 40/40 에피소드 성공, 리더(가짜 포함) 텔레오퍼레이션 녹화, 커버리지 히트맵
- 실제: 리더→속도 제한→팔로워 중계 녹화, 대상 색 무작위 시연 v4 100개+ (저장마다 팀 양식 Excel 보고서)
- 학습: 경량 ACT(CPU) + LeRobot 원본 ACT(GPU, 대상 색 입력) → 강의장 실행에서 **색 입력을 무시**하는 문제 발견
  → 대상 색 강조 + 밝기 보강으로 재학습: 고른 색으로 가는 비율 35% → 82% (강의장 장면 95%) ([문제·해결 기록](src/omx_block_sort/docs/ISSUES.md))
- 강의장 배치 모드 녹화 v5(111개 사용)로 ACT 재학습 중 (저장본마다 강의장 시험 세트로 자동 채점·멈춤)
- **말로 실행**("빨간 블럭 넣어줘") + **SmolVLA**(문장으로 지시받는 VLA) 비교 ([SMOLVLA.md](src/omx_block_sort/docs/SMOLVLA.md))

---

## 2. System Architecture

### 흐름
```
리더로 시연 녹화 ──► HDF5 (영상 2개 + 관절 + 명령, 30 Hz) ──► 경량 ACT 학습 ──► 정책 실행 (실제 / 시뮬)
  real_view.py           datasets/block_sort_real          train_ui.py        policy_run.py
  teleop_leader.py (시뮬)  datasets/block_sort_teleop
```

### 패키지
| 경로 | 내용 |
|---|---|
| [`src/omx_block_sort`](src/omx_block_sort/README.md) | **블럭 정리** 본체: MuJoCo 씬·IK 전문가, 시뮬/실제 녹화 UI, 경량 ACT 학습 UI, 정책 실행 UI, 팔로워 중계 launch (순수 Python, colcon 빌드 제외) |
| `src/omx_mujoco` | OMX-F MuJoCo + ros2_control (Gazebo와 같은 컨트롤러) |

작업 구성(로봇·블럭·상자·카메라·제어 주기)은 [src/omx_block_sort/README.md 구성](src/omx_block_sort/README.md#구성), 데이터 형식은 [데이터 형식 (ACT/ALOHA HDF5)](src/omx_block_sort/README.md#데이터-형식-actaloha-hdf5), 폴더·데이터·모델 구성은 [src/omx_block_sort/docs/STRUCTURE.md](src/omx_block_sort/docs/STRUCTURE.md)에 있습니다.

---

## 3. Environment & Dependencies

환경: Ubuntu 24.04 · ROS 2 Jazzy · Python venv(MuJoCo, PyTorch CPU, OpenCV) · ROBOTIS `~/omx_ws` 위에 오버레이 (원본 수정 없음)

> 데이터셋(`datasets/`), 학습된 모델(`models/`), 실행 녹화(`rollouts/`), 녹화 보고서(`report/`)는 용량 때문에 저장소에 넣지 않음.

---

## 4. Installation & Build

- 시뮬·학습용 venv 만들기: [src/omx_block_sort/README.md "실행"](src/omx_block_sort/README.md#실행)
- 다른 PC(강의장 노트북)에 설치·실행: [src/omx_block_sort/docs/RUN_ON_LAB_PC.md](src/omx_block_sort/docs/RUN_ON_LAB_PC.md)

---

## 5. How to Run (Simulation / Real)

| 무엇을 | 어디에 |
|---|---|
| 시뮬레이션 (MuJoCo 뷰어·자동 시연) | [src/omx_block_sort/README.md "실행"](src/omx_block_sort/README.md#실행) |
| 시뮬레이션 + 리더 시연 (teleop) | [src/omx_block_sort/README.md "리더로 직접 시연하기"](src/omx_block_sort/README.md#리더로-직접-시연하기-teleop) |
| 실물: 리더로 팔로워 움직이기 · 녹화 | [src/omx_block_sort/README.md "실제 로봇"](src/omx_block_sort/README.md#실제-로봇-리더로-팔로워-움직이기--실제-영상-보기), [src/omx_block_sort/docs/DATA_COLLECTION.md](src/omx_block_sort/docs/DATA_COLLECTION.md) |
| 학습 → 실물 정책 실행 | [src/omx_block_sort/docs/TRAIN_AND_RUN.md](src/omx_block_sort/docs/TRAIN_AND_RUN.md), [src/omx_block_sort/README.md "정책 실행"](src/omx_block_sort/README.md#정책-실행-policy_runpy) |

**데이터를 직접 모아 보려면 → [실물 데이터 모으기 따라하기](src/omx_block_sort/docs/DATA_COLLECTION.md)**

자세한 실행 방법·데이터 형식·설계 메모는 [src/omx_block_sort/README.md](src/omx_block_sort/README.md).

---

## 6. Troubleshooting & Key Issues

개발 중 겪은 문제와 해결(현상 → 원인 → 해결 → 결과)은 [src/omx_block_sort/docs/ISSUES.md](src/omx_block_sort/docs/ISSUES.md)에, 현장 실행 중 문제 대응은 [src/omx_block_sort/docs/RUN_ON_LAB_PC.md "문제가 생기면"](src/omx_block_sort/docs/RUN_ON_LAB_PC.md#문제가-생기면)에 있습니다.

---

## 7. 더 자세한 문서

- [docs/README.md](docs/README.md): 문서 색인 (기획 · 설계 · 의사결정 · 기술 검증 · V&V · 트러블슈팅 분류)
- [src/omx_block_sort/README.md](src/omx_block_sort/README.md): 실행 방법 · 데이터 형식 · 설계 메모 · 진행 기록 전체
