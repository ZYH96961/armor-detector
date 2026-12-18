# -*- coding: utf-8 -*-
"""
【解算】cv2.solvePnP：2D 角点 + 3D 物点 → 相机系位姿 (rvec, tvec)。

做什么：
  full     —— 直接把畸变系数 D 交给 solvePnP 迭代求解（推荐，题面建议之一）
  undistort—— 先 undistortPoints 去畸变，再用零畸变求解（题面建议的另一条路）

为什么：
  检测只给"图上四边形"，PnP 用已知物理尺寸把像素换算成米，得到目标在相机系的
  位置——这是自动瞄准测距和阶段 5 TF 发布的基础。两条路都应给出一致结果。

输入输出：
  solve_pnp(obj_pts(4,3), img_pts(4,2), K(3,3), D(1x5), method)
    -> (ok:bool, rvec(3,1), tvec(3,1))
"""

import cv2
import numpy as np


def solve_pnp(obj_pts, img_pts, K, D, method="full"):
    """解 PnP，返回 (ok, rvec 3x1, tvec 3x1)。"""
    img = np.asarray(img_pts, dtype=np.float64).reshape(-1, 1, 2)
    if method == "undistort":
        und = cv2.undistortPoints(img, K, D, P=K)
        ok, rvec, tvec = cv2.solvePnP(obj_pts, und, K, None,
                                     flags=cv2.SOLVEPNP_ITERATIVE)
    elif method == "full":
        ok, rvec, tvec = cv2.solvePnP(obj_pts, img, K, D,
                                     flags=cv2.SOLVEPNP_ITERATIVE)
    else:
        raise ValueError("未知 PnP 方法: %s" % method)
    return ok, rvec, tvec
