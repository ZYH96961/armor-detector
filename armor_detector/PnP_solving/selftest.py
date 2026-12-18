
from phase_log import get_logger, STAGE_PNP  # noqa: E402
log = get_logger(STAGE_PNP, "selftest")

# -*- coding: utf-8 -*-
"""
【自检】用合成已知位姿验证 PnP + 重投影链路本身正确（不需模型/视频）。

做什么：
  造一个已知位姿（绕 x -10°、绕 y +8°、相机前 5 m），把 3D 物点投影成 2D 角点，
  再用 solvePnP 解回来，比较距离与重投影误差。

为什么：
  跑真实数据前先确认"算法本身没错"。若自检 FAIL，问题一定在物点顺序/内参
  换算，而不是检测或视频；这是定位问题的第一道分水岭。

输入输出：
  run(config_dir, lens, intr_mode, obj_order, pnp_method) -> 无返回（打印 PASS/FAIL）
"""

import math
import cv2
import numpy as np

from calibration.intrinsics import load_intrinsics, adapt_intrinsics
from object_points.build import object_points
from solve.pnp import solve_pnp
from reprojection.project import reproject, reproj_errors


def run(config_dir, lens, intr_mode, obj_order, pnp_method):
    """合成已知位姿自检，打印 PASS/FAIL。"""
    K, D, calib_wh = load_intrinsics(config_dir, lens)
    K, D = adapt_intrinsics(K, D, calib_wh, (1624, 1240), intr_mode)
    obj = object_points(0.225, 0.055, obj_order)

    Rx = np.array([[1, 0, 0],
                   [0, math.cos(-0.17), -math.sin(-0.17)],
                   [0, math.sin(-0.17), math.cos(-0.17)]])
    Ry = np.array([[math.cos(0.14), 0, math.sin(0.14)],
                   [0, 1, 0],
                   [-math.sin(0.14), 0, math.cos(0.14)]])
    rvec_true = cv2.Rodrigues(Ry.dot(Rx))[0]
    tvec_true = np.array([[0.3], [-0.2], [5.0]])
    proj, _ = cv2.projectPoints(obj, rvec_true, tvec_true, K, D)
    img = proj.reshape(-1, 2)

    ok, rvec, tvec = solve_pnp(obj, img, K, D, pnp_method)
    back = reproject(obj, rvec, tvec, K, D)
    mean_e, max_e, _ = reproj_errors(img, back)
    dist_err = abs(float(np.linalg.norm(tvec)) - float(np.linalg.norm(tvec_true)))
    log.important("===== 自检（合成已知位姿，无噪声）=====")
    log.info("PnP 成功: %s" % ok)
    log.info("真值距离 %.6f m，解出 %.6f m，差 %.2e m" %
          (np.linalg.norm(tvec_true), np.linalg.norm(tvec), dist_err))
    log.info("重投影误差 mean=%.3e px  max=%.3e px" % (mean_e, max_e))
    # 迭代解残差在 1e-5 px / 1e-6 m 量级属正常，阈值放宽到远小于 1 px
    if ok and mean_e < 1e-3 and dist_err < 1e-4:
        log.important("结论：PASS —— PnP 解算链路正确")
    else:
        log.important("结论：FAIL —— 检查 obj_order / intrinsics mode")
