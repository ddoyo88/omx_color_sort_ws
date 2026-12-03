"""카메라 상태 UI 공용 그리기 (sim_ui.py, teleop_leader.py에서 사용)."""
import cv2
import numpy as np

from . import scene as S

W, H = 400, 300
COLOR_BGR = {c: tuple(int(255 * v) for v in reversed(S.COLORS[c][:3])) for c in S.COLOR_NAMES}


def depth_to_color(d, near=450, far=690):
    """uint16 mm → BGR 컬러맵 (가까울수록 따뜻한 색, 0=검정)."""
    x = np.clip((far - d.astype(np.float32)) / (far - near), 0, 1)
    c = cv2.applyColorMap((x * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    c[d == 0] = 0
    return c


def label(img, text, sub=None):
    cv2.rectangle(img, (0, 0), (img.shape[1], 22), (30, 30, 30), -1)
    cv2.putText(img, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    if sub:
        cv2.putText(img, sub, (img.shape[1] - 8 - 7 * len(sub), 16), cv2.FONT_HERSHEY_SIMPLEX,
                    0.42, (180, 220, 255), 1, cv2.LINE_AA)
    return img


def status_panel(env, header, action, hints, badge=None):
    """header: 첫 줄 텍스트, badge: (text, BGR) 오른쪽 위 강조 표시 (예: REC)."""
    p = np.full((150, 2 * W, 3), 245, np.uint8)
    q = env.data.qpos[env.state_qadr]

    def put(t, x, y, c=(30, 30, 30), s=0.5):
        cv2.putText(p, t, (x, y), cv2.FONT_HERSHEY_SIMPLEX, s, c, 1, cv2.LINE_AA)

    put(header, 10, 22)
    if badge:
        text, col = badge
        cv2.rectangle(p, (2 * W - 150, 6), (2 * W - 8, 30), col, -1)
        cv2.putText(p, text, (2 * W - 142, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 255, 255), 1, cv2.LINE_AA)
    for i, n in enumerate(['j1', 'j2', 'j3', 'j4', 'j5', 'grip']):
        x = 10 + i * 130
        put(n, x, 50, (90, 90, 90))
        put(f'{q[i]:+.2f}', x + 34, 50)
        put(f'cmd {action[i]:+.2f}', x, 70, (120, 120, 120), 0.42)
        v = np.clip((q[i] + np.pi) / (2 * np.pi), 0, 1) if i < 5 else np.clip(q[i], 0, 1)
        cv2.rectangle(p, (x, 78), (x + 110, 86), (210, 210, 210), -1)
        cv2.rectangle(p, (x, 78), (x + int(110 * v), 86), (90, 140, 230), -1)
    put('blocks in bin:', 10, 118, (90, 90, 90))
    for i, (c, ok) in enumerate(zip(S.COLOR_NAMES, env.success_mask())):
        x = 140 + i * 150
        cv2.rectangle(p, (x, 104), (x + 18, 122), COLOR_BGR[c], -1)
        put(f'{c} {"OK" if ok else "-"}', x + 26, 118, (20, 150, 40) if ok else (90, 90, 90))
    put(hints, 10, 142, (140, 140, 140), 0.42)
    return p


def _fit(img):
    return img if img.shape[:2] == (H, W) else cv2.resize(img, (W, H), interpolation=cv2.INTER_NEAREST)


_front_cache = {}


def camera_grid(env, images=None, front_every=3):
    """images: env.observe()['images']를 넘기면 다시 렌더하지 않고 재사용 (실시간 유지)."""
    images = images or {}
    top = _fit(images['top']) if 'top' in images else env.render('top', W, H)
    depth_mm = _fit(images['top_depth']) if 'top_depth' in images else env.render_depth('top', W, H)
    wrist = _fit(images['wrist']) if 'wrist' in images else env.render('wrist', W, H)
    top = cv2.cvtColor(top, cv2.COLOR_RGB2BGR)
    wrist = cv2.cvtColor(wrist, cv2.COLOR_RGB2BGR)
    depth = depth_to_color(depth_mm)
    # 관찰용 front는 학습에 안 쓰므로 몇 프레임마다만 렌더
    n = _front_cache.get('n', 0)
    if n % front_every == 0 or 'img' not in _front_cache:
        _front_cache['img'] = cv2.cvtColor(env.render('front', W, H), cv2.COLOR_RGB2BGR)
    _front_cache['n'] = n + 1
    front = _front_cache['img'].copy()
    valid = depth_mm[depth_mm > 0]
    dsub = f'{valid.min()}-{valid.max()} mm' if valid.size else 'no data'
    return np.vstack([
        np.hstack([label(top, 'top RGB (D435-like)'), label(depth, 'top depth', dsub)]),
        np.hstack([label(wrist, 'wrist'), label(front, 'front (viewer only)')]),
    ])


def compose(env, header, action, hints, badge=None, images=None):
    return np.vstack([camera_grid(env, images), status_panel(env, header, action, hints, badge)])
