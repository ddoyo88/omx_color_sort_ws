"""LeRobot ACT 추론 서버 — .venv_lerobot 파이썬으로 실행 (policy_run.py가 자식 프로세스로 띄움).

ROS·MuJoCo가 있는 시스템 파이썬(numpy 1.x)과 LeRobot venv(numpy 2.x, torch)를 섞지 않으려고
추론만 이 프로세스에서 하고, 표준 입출력으로 원시 바이트만 주고받는다 (pickle 없음).

  .venv_lerobot/bin/python scripts/lerobot_infer_server.py <checkpoints/<스텝>/pretrained_model> [--device cuda]

프로토콜:
  시작 시  stdout 한 줄 JSON: {"chunk": N, "h": H, "w": W, "cams": [...], "device": "...", "state_dim": S}
  요청     stdin: state float32×S (관절 6 [+ 대상 색 원-핫 4]) + 카메라마다 uint8 H×W×3 RGB (cams 순서)
  응답     stdout: float32 N×6 (rad, 학습 데이터 action과 같은 관절 순서)
"""
import argparse
import json
import sys

import numpy as np
import torch


def read_exact(f, n):
    buf = bytearray()
    while len(buf) < n:
        b = f.read(n - len(buf))
        if not b:
            return None
        buf += b
    return bytes(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('model_dir')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    out = sys.stdout.buffer
    sys.stdout = sys.stderr          # 불러오는 동안 라이브러리 출력이 프로토콜(stdout)에 섞이지 않게

    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.policies.act.modeling_act import ACTPolicy
    from lerobot.policies.factory import make_pre_post_processors

    # ImageNet 백본 가중치를 받지 않음 (학습된 전체 가중치를 바로 덮어씀) → 인터넷 없는 PC에서도 실행
    cfg = PreTrainedConfig.from_pretrained(args.model_dir)
    if hasattr(cfg, 'pretrained_backbone_weights'):
        cfg.pretrained_backbone_weights = None
    policy = ACTPolicy.from_pretrained(args.model_dir, config=cfg)
    policy.config.device = args.device
    policy.to(args.device).eval()
    pre, post = make_pre_post_processors(policy.config, pretrained_path=args.model_dir,
                                         preprocessor_overrides={'device_processor': {'device': args.device}})
    cams = [k for k in policy.config.image_features]          # observation.images.top, ...
    h, w = policy.config.image_features[cams[0]].shape[1:]
    chunk = policy.config.chunk_size
    sdim = policy.config.input_features['observation.state'].shape[0]
    out.write((json.dumps({'chunk': chunk, 'h': h, 'w': w, 'device': args.device,
                           'cams': [c.rsplit('.', 1)[-1] for c in cams], 'state_dim': sdim}) + '\n').encode())
    out.flush()

    inp = sys.stdin.buffer
    img_n = h * w * 3
    while True:
        sn = 4 * sdim
        raw = read_exact(inp, sn + img_n * len(cams))
        if raw is None:
            return
        state = np.frombuffer(raw[:sn], np.float32)
        batch = {'observation.state': torch.from_numpy(state.copy()), 'task': ''}
        for i, c in enumerate(cams):
            img = np.frombuffer(raw[sn + i * img_n:sn + (i + 1) * img_n], np.uint8).reshape(h, w, 3)
            batch[c] = torch.from_numpy(img.copy()).permute(2, 0, 1).float() / 255.0   # 학습 때와 같은 [0,1] CHW
        with torch.no_grad():
            b = pre(batch)
            act = policy.predict_action_chunk(b)                  # (1, chunk, 6) 정규화된 값
            act = post(act)                                       # rad
        out.write(act[0].float().cpu().numpy().astype(np.float32).tobytes())
        out.flush()


if __name__ == '__main__':
    main()
