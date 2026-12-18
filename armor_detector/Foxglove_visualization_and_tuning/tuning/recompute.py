
from phase_log import get_logger, STAGE_FOXGLOVE  # noqa: E402
log = get_logger(STAGE_FOXGLOVE, "tuning.recompute")

# -*- coding: utf-8 -*-
"""
【重算】参数变化后用新阈值重新检测 + PnP 解算，并对目标位姿做 EMA 平滑。

做什么：
  Recomputer 持有一个 ONNX net + 内参 K/D + 可选平滑状态。
    recompute(frame_bgr) 用当前 params 跑阶段2检测 → 阶段4 PnP → 返回新 scene；
    ema_update() 对目标 pos_base/quat 做指数平滑，抑制抖动。

为什么：
  "实时调参生效"的验证方式：改 conf_th 后检测框数量/距离应变化，画面随之更新。
  为不重复实现算法，这里直接复用现成模块：
    检测用 detector_py.detect（单体版，签名含 conf_th/iou_th/sat_min/color_resp_min）；
    PnP 用 cv2.solvePnP + 阶段4同款物点顺序/内参换算（内联精简实现，避免跨包 config 冲突）。

输入输出：
  Recomputer(model, config_dir, video_wh, params) -> .recompute(bgr) -> scene dict
"""

import os
import sys
import numpy as np
import cv2

from config import ARMOR_DIR, read_yaml, resolve_input
from scene.assemble import build_object_points

SMALL = (0.135, 0.055)
LARGE = (0.225, 0.055)


def _load_intrinsics(config_dir, video_wh, lens="6mm"):
    """读 6mm 内参并按 scale 换算到视频分辨率（与阶段4完全一致）。"""
    d = read_yaml(os.path.join(config_dir, "camera_intrinsics_%s.yaml" % lens))
    K = np.array(d["camera_matrix"]["data"], dtype=np.float64).reshape(3, 3)
    D = np.array(d["distortion_coefficients"]["data"], dtype=np.float64).reshape(-1)
    sw, sh = int(d["image_width"]), int(d["image_height"])
    dw, dh = video_wh
    sx, sy = dw / float(sw), dh / float(sh)
    K[0, 0] *= sx; K[0, 2] *= sx; K[1, 1] *= sy; K[1, 2] *= sy
    return K, D


def _rpy_to_R(r, p, y):
    """URDF rpy(rad) → 旋转矩阵，固定轴 R=Rz(y)Ry(p)Rx(r)。"""
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def _base_to_optical(config_dir):
    """读外参 YAML → (R_base_opt 3x3, t_base_opt 3,)，把相机光学系点转到 base_link。"""
    d = read_yaml(os.path.join(config_dir, "camera_extrinsics.yaml"))
    g = d["gimbal2camera"]
    c = d["camera2optical"]
    t_g = np.array([g["translation"][k] for k in ("x", "y", "z")], dtype=np.float64)
    R_g = _rpy_to_R(*[float(v) for v in g["rotation_rpy"]])
    t_c = np.array([c["translation"][k] for k in ("x", "y", "z")], dtype=np.float64)
    R_c = _rpy_to_R(*[float(v) for v in c["rotation_rpy"]])
    # T_base_opt = T_base_cam · T_cam_opt
    R = R_g @ R_c
    t = R_g @ t_c + t_g
    return R, t


class Recomputer:
    """用当前参数对单帧重新检测+PnP，输出 scene；带 EMA 平滑。"""

    def __init__(self, model, config_dir, video_wh, params, base_to_opt=None):
        self.params = dict(params)
        self.K, self.D = _load_intrinsics(config_dir, video_wh)
        self.R_bo, self.t_bo = _base_to_optical(config_dir)
        self.video_wh = video_wh
        self.net = None
        if model and os.path.isfile(resolve_input(model)):
            self.net = cv2.dnn.readNetFromONNX(resolve_input(model))
        self._prev = {}          # armor_idx -> {"pos":np3, "quat":np4}
        self.base_to_opt = base_to_opt  # 预留：base_link→optical 变换，未在离线路径使用

    def set_params(self, params):
        """更新参数（已由 params.validate 清洗）。"""
        self.params.update(params)

    def _detect(self, bgr):
        if self.net is None:
            return []
        # 复用阶段2检测器。容器里没有单体 detector_py.py，只有模块化目录，
        # 所以按【文件路径】用 importlib 加载，避免 `import main` 命中阶段6自己的 main。
        p = self.params
        try:
            from detector_py import detect
            return detect(self.net, bgr, conf_th=p.get("conf_th", 0.5),
                          iou_th=p.get("iou_th", 0.5),
                          sat_min=p.get("sat_min", 60.0),
                          color_resp_min=p.get("color_resp_min", 3.0))
        except ImportError:
            pass

        mod_dir = os.path.join(ARMOR_DIR, "Processing_and_converting_image_information")
        mod_main = os.path.join(mod_dir, "main.py")
        if not os.path.isfile(mod_main):
            log.info("[重检测警告] 找不到阶段2检测实现: %s" % mod_main)
            return []
        # 阶段2 main.py 顶部 `from config import CONF_TH,...` 会命中本模块的 config，
        # 加载期间摘掉 config 缓存，让它按 mod_dir 导入自己的 config.py，之后恢复。
        import importlib.util
        saved_config = sys.modules.pop("config", None)
        inserted = mod_dir not in sys.path
        if inserted:
            sys.path.insert(0, mod_dir)  # 让阶段2的子模块 preprocess/postprocess 可导入
        try:
            spec = importlib.util.spec_from_file_location("_stage2_detect_main", mod_main)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            out = mod.detect(self.net, bgr,
                             conf_th=p.get("conf_th", 0.5),
                             sat_min=p.get("sat_min", 60.0),
                             color_resp_min=p.get("color_resp_min", 3.0))
            return [(a.pts, a.conf, a.cls, a.color) for a in out]
        except Exception as exc:
            log.info("[重检测失败] %s: %s" % (type(exc).__name__, exc))
            return []
        finally:
            sys.modules.pop("config", None)
            if saved_config is not None:
                sys.modules["config"] = saved_config
            if inserted:
                sys.path.remove(mod_dir)

    def recompute(self, bgr, frame=0):
        """对一帧重新检测+PnP → scene dict（结构与 scene.assemble 一致）。"""
        dets = self._detect(bgr)
        targets, smooth_state = [], {}
        alpha = self.params.get("smooth_alpha", 1.0)
        method = self.params.get("pnp_method", "full")

        for idx, (pts, conf, cls, color) in enumerate(dets):
            pts = np.asarray(pts, dtype=np.float64).reshape(4, 2)
            sz = LARGE if int(cls) == 5 else SMALL
            obj = build_object_points(*sz)
            rvec_in = np.zeros((3, 1), dtype=np.float64)
            img = pts.reshape(-1, 1, 2)
            if method == "undistort":
                und = cv2.undistortPoints(img, self.K, self.D, P=self.K)
                ok, rvec, tvec = cv2.solvePnP(obj, und, self.K, None,
                                             flags=cv2.SOLVEPNP_ITERATIVE)
            else:
                ok, rvec, tvec = cv2.solvePnP(obj, img, self.K, self.D,
                                             flags=cv2.SOLVEPNP_ITERATIVE)
            if not ok:
                continue
            proj = cv2.projectPoints(obj, rvec, tvec, self.K, self.D)[0].reshape(4, 2)
            e = np.linalg.norm(pts - proj, axis=1)
            pos = tvec.ravel().astype(float)

            # 相机光学系 tvec → base_link（与阶段5离线 scene 同一约定）
            pos_base = self.R_bo @ pos + self.t_bo

            # EMA 平滑：pos_new = a*pos + (1-a)*pos_prev；位姿四元数暂不平滑（演示位置为主）
            prev = self._prev.get(idx)
            if prev is not None:
                pos_base = alpha * pos_base + (1.0 - alpha) * prev["pos"]
            smooth_state[idx] = {"pos": pos_base.copy()}

            targets.append({
                "armor": idx, "cls": int(cls), "color": int(color),
                "corners": [[round(float(x), 2), round(float(y), 2)] for x, y in pts],
                "reproj": [[round(float(x), 2), round(float(y), 2)] for x, y in proj],
                "err_mean": round(float(e.mean()), 3), "err_max": round(float(e.max()), 3),
                "dist": round(float(np.linalg.norm(pos_base)), 4),
                "pos_base": [round(float(v), 4) for v in pos_base],
                "quat": [0.0, 0.0, 0.0, 1.0],  # 实时路径只演示位置，朝向留给离线 scene
            })
        self._prev = smooth_state
        return {"frame": int(frame), "image_wh": [int(bgr.shape[1]), int(bgr.shape[0])],
                "targets": targets}
