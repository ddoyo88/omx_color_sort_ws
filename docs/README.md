# 문서 색인

이 저장소의 문서를 로보틱스 실전 프로젝트 문서화 가이드의 분류(Notion 4단계 + V&V + 포트폴리오)에 맞춰 묶은 목록입니다. 문서 내용과 위치는 그대로이고(상세 문서는 `src/omx_block_sort/docs/`), 찾기 쉽게 분류만 했습니다.

| 분류 (가이드) | 무엇을 담나 | 이 프로젝트의 문서 |
|---|---|---|
| **1. 기획 (PRD)** | 해결할 문제, 목표, 범위, 타겟 환경 | [README 1장](../README.md#1-한-줄-요약--시연), [omx_block_sort README "진행 단계"](../src/omx_block_sort/README.md#진행-단계) |
| **2. 설계 (Architecture)** | 노드 구성, 데이터 흐름, 하드웨어 구성 | [README 2장](../README.md#2-system-architecture), [omx_block_sort README "구성"·"파일"·"데이터 형식"](../src/omx_block_sort/README.md#구성), [STRUCTURE.md](../src/omx_block_sort/docs/STRUCTURE.md) (데이터·모델·코드 구성) |
| **3. 의사결정 기록 (Decision Log / ADR)** | 안건 → 결정 → 근거 | [SMOLVLA.md "ACT와 비교"](../src/omx_block_sort/docs/SMOLVLA.md#act와-비교), [PPT_RESULTS.md](../src/omx_block_sort/docs/PPT_RESULTS.md) (ACT vs VLA, 최종 구성 선택), [omx_block_sort README "캘리브레이션이 필요한가?"](../src/omx_block_sort/README.md#캘리브레이션이-필요한가), [STRUCTURE.md "이름 규칙"](../src/omx_block_sort/docs/STRUCTURE.md#이름-규칙-12-12-바꿈) |
| **4. 기술 검증 (PoC / 실험 일지)** | 가설 → 실험 → 수치 → 결론, 폐기 사유 | [omx_block_sort README "진행 기록"](../src/omx_block_sort/README.md#진행-기록), [SMOLVLA.md "결과"](../src/omx_block_sort/docs/SMOLVLA.md#결과-12-11) |
| **5. 검증 (V&V)** | 시험 조건, 통과 기준, 측정 결과, 증빙 | [omx_block_sort README "검증 결과"](../src/omx_block_sort/README.md#검증-결과), [LAB_TEST_1212.md](../src/omx_block_sort/docs/LAB_TEST_1212.md) (강의장 시험 목록·성공률 재기), [TRAIN_AND_RUN.md ③-A 4)](../src/omx_block_sort/docs/TRAIN_AND_RUN.md) (색 입력 시험 합격 기준) |
| **6. 트러블슈팅** | 현상 → 원인 → 해결 → 결과 | [ISSUES.md](../src/omx_block_sort/docs/ISSUES.md) (문제 17건), [RUN_ON_LAB_PC.md "문제가 생기면"](../src/omx_block_sort/docs/RUN_ON_LAB_PC.md#문제가-생기면), [LAB_TEST_1212.md "문제가 생기면"](../src/omx_block_sort/docs/LAB_TEST_1212.md#6-문제가-생기면) |
| **7. 실행·재현 (GitHub)** | 설치, 빌드, 실행 명령 | [README 3~5장](../README.md#3-environment--dependencies), [DATA_COLLECTION.md](../src/omx_block_sort/docs/DATA_COLLECTION.md), [TRAIN_AND_RUN.md](../src/omx_block_sort/docs/TRAIN_AND_RUN.md), [RUN_ON_LAB_PC.md](../src/omx_block_sort/docs/RUN_ON_LAB_PC.md) |
| 발표 | 발표용 정리 | [PPT_RESULTS.md](../src/omx_block_sort/docs/PPT_RESULTS.md) |

## 자료 폴더
- [assets/](assets/): README 시연 GIF (`demo_real_red.gif`: 실물 시연 카메라 화면 영상 `success_6_red.mp4`에서 10초. 원본 영상은 용량 때문에 저장소 밖 `report/`에 있음)
