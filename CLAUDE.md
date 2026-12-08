# omx_color_sort_ws — 개인(logan) 포트폴리오 (OMX 1대)

- 이 워크스페이스는 **개인 과제 전용**. 팀 과제(`~/omx_team_ws`) 코드를 가져오거나 섞지 않는다.
- 로봇: OpenMANIPULATOR OMX-F(팔로워) 1대 (+ OMX-L 리더, USB 카메라)
- 환경: Ubuntu 24.04 / ROS 2 Jazzy, ROS_DOMAIN_ID=37
- 기반: `~/omx_ws` (ROBOTIS 원본, 수정 금지) 위에 오버레이 빌드

## 프로젝트 목표
카메라 기반 색상 분류 Pick & Place — MuJoCo 시뮬레이션에서 검증 후 실제 로봇 적용.
확장: 리더–팔로워 시연 데이터 + LeRobot(ACT) 모방학습과 비교.

## 패키지
- `src/omx_mujoco` — OMX-F MuJoCo + ros2_control (Gazebo와 같은 컨트롤러)
- `src/omx_block_sort` — **블럭 정리** 프로젝트: 색 블럭 분류 MuJoCo 시뮬 + 시연 데이터 수집 (순수 Python, `.venv` 사용, COLCON_IGNORE)

## 작업 규칙
- 작업 단위마다 바로 git 커밋, README 항상 갱신

## 빌드
```bash
ws_me            # 별칭: 기반+개인 환경 로드, cd
colcon build --symlink-install && source install/setup.bash
```
