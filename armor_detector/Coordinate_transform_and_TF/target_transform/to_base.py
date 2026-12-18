# -*- coding: utf-8 -*-
"""
【目标位姿】把阶段 4 的相机系位姿 (rvec/tvec) 转到 base_link。

做什么：
  load_gimbal()      读 frame_pose.csv → {frame: (roll,pitch,yaw)_rad}（可选）
  transform_targets()对每个 PnP 目标：
      相机光学系 tvec/rvec → base_link 位置 + 姿态，输出带 T_base_armor 的记录。

为什么：
  PnP 解出的位姿在相机坐标系（OpenCV 光学系 x右/y下/z前），下游瞄准/TF 发布
  要的是机器人 base_link 系（x前/y左/z上）。必须经过外参链
      p_base = T_base_optical · p_optical
  才对。要点：
    - tvec 是"装甲板中心在相机光学系的位置"，直接用 T_base_optical 的左乘即可；
    - rvec 是"装甲板姿态相对相机光学系"，base 下姿态 = R_base_optical · R_armor；
    - 光学旋转 -π/2,0,-π/2 已含在 T_base_optical 里，不能再额外转一次。

  use_gimbal_pose=True 时，把串口的 roll/pitch/yaw 按 URDF rpy 约定合成进
  base→camera_link（绕 base 原点旋转相机安装姿态）。默认关闭：题面/URDF 明确
  采用固定 TF 约定，示意模型不随串口姿态转动；开启属于"按题目要求"的可选项。

输入输出：
  load_gimbal(pose_csv) -> dict[int, tuple(r,p,y)]
  transform_targets(pnp_rows, chain, gimbal, use_gimbal, extr=None)
      -> list[dict]，每个含 frame/armor/cls/color/pos_base(3,)/R_base_armor(3x3)/T_base_armor(4x4)/dist
"""

import numpy as np
from frame_math.rotation import rvec_to_R, rpy_to_R
from frame_math.transform import make_transform, compose


def load_gimbal(pose_csv):
    """读 frame_pose.csv → {frame: (roll_rad, pitch_rad, yaw_rad)}。"""
    from config import read_csv
    out = {}
    for r in read_csv(pose_csv):
        out[int(r["frame"])] = (float(r["roll_rad"]),
                                float(r["pitch_rad"]),
                                float(r["yaw_rad"]))
    return out


def transform_targets(pnp_rows, chain, gimbal=None, use_gimbal=False, extr=None):
    """把 PnP 相机系位姿逐目标转到 base_link。"""
    T_base_opt = chain["T_base_optical"]
    results = []
    for r in pnp_rows:
        frame = int(r["frame"])
        armor = int(r["armor"])
        tvec = np.array([float(r["tx"]), float(r["ty"]), float(r["tz"])])
        rvec = np.array([float(r["rx"]), float(r["ry"]), float(r["rz"])])

        T_used = T_base_opt
        if use_gimbal and gimbal and frame in gimbal:
            # 串口姿态按 URDF rpy 合成到 base→camera_link，再接光学旋转
            roll, pitch, yaw = gimbal[frame]
            R_gimbal = rpy_to_R(roll, pitch, yaw)
            t_install = np.array(extr["gimbal2camera"]["t"])  # 固定安装平移
            T_base_cam_dyn = make_transform(R_gimbal, t_install)
            T_used = compose(T_base_cam_dyn, chain["T_cam_optical"])

        p_base = T_used[:3, :3] @ tvec + T_used[:3, 3]
        R_armor_opt = rvec_to_R(rvec)
        R_base_armor = T_used[:3, :3] @ R_armor_opt
        T_base_armor = make_transform(R_base_armor, p_base)
        results.append({
            "frame": frame, "armor": armor,
            "cls": r.get("cls", ""), "color": r.get("color", ""),
            "size": r.get("size", ""),
            "pos_base": p_base, "R_base_armor": R_base_armor,
            "T_base_armor": T_base_armor,
            "dist": float(np.linalg.norm(p_base)),
            "cam_dist": float(r["dist"]),  # 同一行的相机系距离，验收直接用，不回查
            "err_mean": float(r.get("err_mean", 0.0)),
        })
    return results
