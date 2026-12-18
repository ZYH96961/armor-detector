
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "tf_tree.build")

# -*- coding: utf-8 -*-
"""
【TF 树 ①】构建并打印 base_link → camera_link → camera_optical_frame 链。

做什么：
  build_chain() 把两段外参组成 TF 边列表，并算出累积变换
    T_base_cam        : base←camera_link
    T_base_optical    : base←optical = T_base_cam @ T_cam_optical
  print_tree() 打印树形结构与 tf2_echo 风格的平移/旋转，便于无 ROS2 时核对。

为什么：
  验收要求 "tf2_echo 能查到完整链"。本容器没装 ROS2，先用纯 Python 把链算出来、
  打印成 tf2_echo 风格，再把同样的数值导出成 ROS2 消息（static_msg.py），
  到了 ROS2 容器里跑 ros2_node/ 的节点即可发布真实 /tf_static。

输入输出：
  build_chain(extrinsics) -> {"edges":[...], "T_base_cam":4x4, "T_base_optical":4x4}
  print_tree(chain) -> 无返回（打印）
"""

import numpy as np
from frame_math.rotation import R_to_quaternion


def build_chain(extrinsics):
    """把两段外参组成 TF 链，返回边列表 + 累积变换。"""
    T_base_cam = extrinsics["T_base_cam"]
    T_cam_opt = extrinsics["T_cam_optical"]
    T_base_opt = T_base_cam @ T_cam_opt
    edges = [
        dict(parent="base_link", child="camera_link", T=T_base_cam,
             source="gimbal2camera"),
        dict(parent="camera_link", child="camera_optical_frame", T=T_cam_opt,
             source="camera2optical"),
    ]
    return {"edges": edges, "T_base_cam": T_base_cam,
            "T_cam_optical": T_cam_opt, "T_base_optical": T_base_opt}


def _describe(T):
    """把一个父←子变换的平移/旋转(rpy近似)打印成 tf2_echo 风格文本。"""
    t = T[:3, 3]
    q = R_to_quaternion(T[:3, :3])
    # 从四元数反推 rpy（ZYX，自检展示用）
    x, y, z, w = q
    sinr_cosp = 2 * (w * x + y * z)
    cosr_cosp = 1 - 2 * (x * x + y * y)
    roll = np.arctan2(sinr_cosp, cosr_cosp)
    sinp = 2 * (w * y - z * x)
    pitch = np.arcsin(np.clip(sinp, -1, 1))
    siny_cosp = 2 * (w * z + x * y)
    cosy_cosp = 1 - 2 * (y * y + z * z)
    yaw = np.arctan2(siny_cosp, cosy_cosp)
    return ("平移 [%.6f, %.6f, %.6f]  旋转 rpy≈[%.6f, %.6f, %.6f] rad"
            "  四元数 xyzw=[%.6f, %.6f, %.6f, %.6f]" %
            (t[0], t[1], t[2], roll, pitch, yaw, q[0], q[1], q[2], q[3]))


def print_tree(chain):
    """打印 TF 树与每段变换（无 ROS2 时的 tf2_echo 替代）。"""
    log.important("\n===== TF 树 =====")
    log.info("base_link")
    log.info(" └── camera_link             (gimbal2camera)")
    log.info("      └── camera_optical_frame (camera2optical, -π/2,0,-π/2)")
    log.info("\n----- tf2_echo 风格（parent ← child）-----")
    for e in chain["edges"]:
        log.info("  %s ← %s [%s]:" % (e["parent"], e["child"], e["source"]))
        log.info("    " + _describe(e["T"]))
    T = chain["T_base_optical"]
    log.info("  累积 base_link ← camera_optical_frame:")
    log.info("    " + _describe(T))
