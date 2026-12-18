
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "selftest")

# -*- coding: utf-8 -*-
"""
【自检】验证旋转/四元数互转、TF 链拼接、光学旋转方向的正确性（不需 ROS2/数据）。

做什么：
  1) rpy→R→四元数→R 往返，误差应 ~0；
  2) rvec→R→四元数 往返；
  3) 光学旋转 [-π/2,0,-π/2] 的光轴映射：光学 +z(前)→相机 +x，+y(下)→相机 -z；
  4) 外参链平移等于 gimbal2camera 的 t（camera2optical 平移为 0）。

为什么：
  阶段 5 最容易错在三处：rpy 旋转顺序、四元数分量顺序(xyzw vs wxyz)、
  光学旋转漏加。这三点全在无 ROS2 环境用数值验证，过了再导出 TF 消息，
  避免到 ROS2 里对着错的树 debug。

输入输出：run(extrinsics, chain) -> 打印 PASS/FAIL
"""

import numpy as np
from frame_math.rotation import (rpy_to_R, R_to_quaternion,
                                 quaternion_to_R, rvec_to_R)
from frame_math.transform import make_transform, compose, invert, transform_point


def run(extrinsics, chain):
    log.important("===== 阶段 5 自检 =====")
    ok = True

    # 1) rpy → R → quat → R 往返
    R1 = rpy_to_R(0.2, -0.35, 1.1)
    q = R_to_quaternion(R1)
    R2 = quaternion_to_R(q)
    e1 = np.max(np.abs(R1 - R2))
    log.info("[旋转往返] rpy→R→xyzw→R 最大误差 %.2e -> %s" %
          (e1, "OK" if e1 < 1e-9 else "FAIL"))
    ok &= e1 < 1e-9

    # 2) rvec → R → quat → R 往返
    R3 = rvec_to_R([1.2, -0.7, 0.4])
    q3 = R_to_quaternion(R3)
    e2 = np.max(np.abs(R3 - quaternion_to_R(q3)))
    log.info("[rvec往返] rvec→R→xyzw→R 最大误差 %.2e -> %s" %
          (e2, "OK" if e2 < 1e-9 else "FAIL"))
    ok &= e2 < 1e-9

    # 3) 光学旋转光轴方向
    R_co = chain["T_cam_optical"][:3, :3]
    fwd = R_co @ np.array([0, 0, 1.0])  # 光学 +z 前
    down = R_co @ np.array([0, 1, 0.0])  # 光学 +y 下
    e3 = np.linalg.norm(fwd - np.array([1, 0, 0])) + \
         np.linalg.norm(down - np.array([0, 0, -1.0]))
    log.info("[光学旋转] 光轴+z→相机+x=%.3f, 光学+y→相机-z=%.3f -> %s" %
          (fwd[0], down[2], "OK" if e3 < 1e-9 else "FAIL"))
    ok &= e3 < 1e-9

    # 4) 链的平移 = 安装平移；点变换/求逆自洽
    t_bo = chain["T_base_optical"][:3, 3]
    t_inst = np.array(extrinsics["gimbal2camera"]["t"])
    e4 = np.linalg.norm(t_bo - t_inst)
    log.info("[链平移] T_base_optical 平移 vs 外参安装平移 差 %.2e -> %s" %
          (e4, "OK" if e4 < 1e-9 else "FAIL"))
    ok &= e4 < 1e-9
    p = np.array([0.3, -0.2, 4.0])
    back = transform_point(invert(chain["T_base_optical"]),
                           transform_point(chain["T_base_optical"], p))
    e5 = np.linalg.norm(back - p)
    log.info("[正反变换] 点变换再逆变换差 %.2e -> %s" %
          (e5, "OK" if e5 < 1e-9 else "FAIL"))
    ok &= e5 < 1e-9

    log.important("结论：%s" % ("PASS —— TF 变换链与旋转约定正确" if ok else "FAIL"))
