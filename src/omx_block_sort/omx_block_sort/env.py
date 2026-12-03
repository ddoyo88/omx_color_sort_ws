"""블럭 정리 환경: 관절 위치 목표(6) 액션, 관절 상태 + 카메라 이미지 관측."""
import mujoco
import numpy as np

from . import scene as S


class BlockSortEnv:
    def __init__(self, cameras=('top', 'wrist'), width=320, height=240,
                 depth_cameras=S.DEPTH_CAMERAS):
        self.model = S.build_model()
        self.data = mujoco.MjData(self.model)
        self.cameras = tuple(cameras)
        self.width, self.height = width, height
        self.depth_cameras = tuple(c for c in depth_cameras if c in self.cameras)
        self._renderers = {}           # (w, h, depth) → mujoco.Renderer
        m = self.model
        self.arm_qadr = np.array([m.joint(j).qposadr[0] for j in S.ARM_JOINTS])
        self.grip_qadr = m.joint(S.GRIPPER_JOINT).qposadr[0]
        self.grip2_qadr = m.joint('gripper_joint_2').qposadr[0]
        self.state_qadr = np.append(self.arm_qadr, self.grip_qadr)
        self.state_dadr = np.array([m.joint(j).dofadr[0] for j in (*S.ARM_JOINTS, S.GRIPPER_JOINT)])
        self.block_qadr = {c: m.joint(f'block_{c}_joint').qposadr[0] for c in S.COLOR_NAMES}
        self.bin_xy = dict(zip(S.COLOR_NAMES, S.bin_positions()))
        self.rng = np.random.default_rng()
        self.t = 0

    # ---------- reset / step ----------
    def reset(self, seed=None):
        if seed is not None:
            self.rng = np.random.default_rng(seed)
        m, d = self.model, self.data
        mujoco.mj_resetData(m, d)
        d.qpos[self.state_qadr] = S.HOME_Q
        d.qpos[self.grip2_qadr] = -S.HOME_Q[5]
        d.ctrl[:] = S.HOME_Q
        for c, xy in zip(S.COLOR_NAMES, self._sample_block_xy()):
            a = self.block_qadr[c]
            d.qpos[a:a + 3] = [xy[0], xy[1], S.BLOCK_BODY_H / 2 + 0.001]
            mujoco.mju_axisAngle2Quat(d.qpos[a + 3:a + 7], [0, 0, 1],
                                      self.rng.uniform(-np.pi, np.pi))
        for _ in range(100):           # 안착
            mujoco.mj_step(m, d)
        self.t = 0
        return self.observe()

    def _bin_clearance(self, p):
        """점 p(xy)에서 가장 가까운 상자 바깥 경계까지 거리."""
        half = S.BIN_INNER / 2 + S.BIN_WALL
        best = np.inf
        for c in self.bin_xy.values():
            yaw = np.arctan2(c[1], c[0])
            R = np.array([[np.cos(yaw), np.sin(yaw)], [-np.sin(yaw), np.cos(yaw)]])
            d = np.abs(R @ (p - c)) - half
            best = min(best, np.linalg.norm(np.maximum(d, 0)) + min(d.max(), 0))
        return best

    def _sample_block_xy(self, r=S.BLOCK_AREA_RADIUS, ang=S.BLOCK_AREA_ANGLE, min_dist=0.07,
                         bin_margin=0.05):
        pts = []
        while len(pts) < len(S.COLOR_NAMES):
            rr = self.rng.uniform(*r)
            aa = np.deg2rad(self.rng.uniform(-ang, ang))
            p = np.array([rr * np.cos(aa), rr * np.sin(aa)])
            if self._bin_clearance(p) < bin_margin:     # 벌린 손가락이 상자 벽에 걸리지 않게
                continue
            if all(np.linalg.norm(p - q) > min_dist for q in pts):
                pts.append(p)
        return pts

    def step(self, action):
        self.data.ctrl[:] = action
        for _ in range(S.SUBSTEPS):
            mujoco.mj_step(self.model, self.data)
        self.t += 1
        return self.observe()

    # ---------- observation ----------
    def observe(self, images=True):
        obs = {
            'qpos': self.data.qpos[self.state_qadr].copy(),
            'qvel': self.data.qvel[self.state_dadr].copy(),
        }
        if images:
            obs['images'] = {c: self.render(c) for c in self.cameras}
            for c in self.depth_cameras:
                obs['images'][f'{c}_depth'] = self.render_depth(c)
        return obs

    def _get_renderer(self, w, h, depth):
        key = (w, h, depth)
        if key not in self._renderers:
            r = mujoco.Renderer(self.model, h, w)
            if depth:
                r.enable_depth_rendering()
            self._renderers[key] = r
        return self._renderers[key]

    def render(self, camera, width=None, height=None):
        r = self._get_renderer(width or self.width, height or self.height, False)
        r.update_scene(self.data, camera=camera)
        return r.render()

    def render_depth(self, camera, width=None, height=None):
        """깊이 이미지 uint16 [mm] (RealSense z16과 같은 형식, 범위 밖 0)."""
        r = self._get_renderer(width or self.width, height or self.height, True)
        r.update_scene(self.data, camera=camera)
        z = r.render()
        z = np.where((z > S.DEPTH_RANGE[0]) & (z < S.DEPTH_RANGE[1]), z, 0.0)
        return (z * 1000).astype(np.uint16)

    # ---------- task state ----------
    def block_pose(self, color):
        a = self.block_qadr[color]
        p = self.data.qpos[a:a + 3].copy()
        q = self.data.qpos[a + 3:a + 7]
        yaw = np.arctan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
        return p, yaw

    def block_in_bin(self, color):
        p, _ = self.block_pose(color)
        c = self.bin_xy[color]
        yaw = np.arctan2(c[1], c[0])
        R = np.array([[np.cos(yaw), np.sin(yaw)], [-np.sin(yaw), np.cos(yaw)]])
        local = R @ (p[:2] - c)
        return bool(np.all(np.abs(local) < S.BIN_INNER / 2) and p[2] < S.BIN_HEIGHT)

    def success_mask(self):
        return np.array([self.block_in_bin(c) for c in S.COLOR_NAMES])

    def close(self):
        for r in self._renderers.values():
            r.close()
        self._renderers.clear()
