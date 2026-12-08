#!/usr/bin/env bash
# 블럭 정리: LeRobot ACT 학습 (GPU). 데이터는 scripts/to_lerobot.py로 먼저 변환.
#
#   scripts/train_lerobot.sh                         # 기본: block_sort_real_v2, 40000 스텝
#   STEPS=2000 scripts/train_lerobot.sh              # 짧게 시험
#   DATASET=block_sort_real_v3 scripts/train_lerobot.sh
#
# 결과: ~/omx_color_sort_ws/models/lerobot_act_<날짜>_<데이터셋>/checkpoints/<스텝>/pretrained_model
# 학습 설정(배치·스텝)은 RTX 4050 Laptop(6 GB) 기준 시작값 — 실측 후 조정 (UNVERIFIED).
set -euo pipefail
WS="$HOME/omx_color_sort_ws"
PY="$WS/.venv_lerobot/bin"
DATASET="${DATASET:-block_sort_real_v2}"
STEPS="${STEPS:-40000}"
BATCH="${BATCH:-8}"
DEVICE="${DEVICE:-cuda}"
OUT="$WS/models/lerobot_act_$(date +%m%d_%H%M)_${DATASET}"

if [ "$DEVICE" = cuda ] && ! "$PY/python" -c 'import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)'; then
    echo "CUDA를 쓸 수 없음 (nvidia-smi 확인). CPU로 하려면 DEVICE=cpu" >&2
    exit 1
fi

exec "$PY/lerobot-train" \
    --dataset.repo_id="local/${DATASET}" \
    --dataset.root="$WS/datasets/lerobot/${DATASET}" \
    --policy.type=act \
    --policy.device="$DEVICE" \
    --policy.push_to_hub=false \
    --batch_size="$BATCH" \
    --steps="$STEPS" \
    --save_freq=5000 \
    --log_freq=100 \
    --num_workers=4 \
    --job_name="act_${DATASET}" \
    --output_dir="$OUT"
