# -*- coding: utf-8 -*-
"""
【重投影验证】projectPoints + 逐点误差统计。

做什么：
  reproject() 把 3D 物点按 (rvec,tvec) 和 K/D 投回图像像素坐标；
  reproj_errors() 算每个角点与检测角点的欧氏像素距离，给出 mean/max/逐点。

为什么：
  这是验收的核心指标——重投影点与检测角点重合，才说明位姿解和角点自洽。
  注意误差小只证明自洽，不证明绝对距离对（详见 README 的重要概念）。

输入输出：
  reproject(obj_pts(4,3), rvec, tvec, K, D) -> (4,2)
  reproj_errors(detected(4,2), projected(4,2)) -> (mean:float, max:float, per_point)
"""

import cv2
import numpy as np


def reproject(obj_pts, rvec, tvec, K, D):
    """把 3D 物点投回图像像素坐标，返回 (4,2)。"""
    proj, _ = cv2.projectPoints(obj_pts, rvec, tvec, K, D)
    return proj.reshape(-1, 2)


def reproj_errors(detected, projected):
    """逐点欧氏误差（像素），返回 (mean, max, per_point)。"""
    e = np.linalg.norm(np.asarray(detected, dtype=np.float64) -
                       np.asarray(projected, dtype=np.float64), axis=1)
    return float(e.mean()), float(e.max()), e
