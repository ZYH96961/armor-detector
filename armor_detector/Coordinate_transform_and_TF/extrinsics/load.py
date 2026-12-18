# -*- coding: utf-8 -*-
"""
【外参】读 camera_extrinsics.yaml 的 gimbal2camera / camera2optical 两段变换。

做什么：
  把 YAML 里两段的 translation + rotation_rpy(rad) 转成 4x4 齐次矩阵：
    T_base_cam   : camera_link  → base_link（base←camera_link）
    T_cam_optical: optical_frame→ camera_link（camera_link←optical）

为什么：
  外参是 TF 树唯一的几何来源，URDF 的 joint origin 也是从这份 YAML 注入的。
  两种关键约定不能错：
    ① rpy 是 URDF 固定轴顺序（RzRyRx），不是内旋；
    ② camera2optical 的 [-π/2,0,-π/2] 是 ROS 光学系旋转，必须加，
      否则相机朝向、PnP 目标位姿整体错（题面明确要求）。

输入输出：
  load_extrinsics(config_dir, filename) -> dict:
    {"T_base_cam": 4x4, "T_cam_optical": 4x4,
     "gimbal2camera": {t:[x,y,z], rpy:[r,p,y]},
     "camera2optical": {...}}
"""

import os
import numpy as np
from config import read_yaml
from frame_math.rotation import rpy_to_R
from frame_math.transform import make_transform


def load_extrinsics(config_dir, filename="camera_extrinsics.yaml"):
    """读外参 YAML → 两段 4x4 齐次矩阵 + 原始 t/rpy。"""
    d = read_yaml(os.path.join(config_dir, filename))
    out = {}
    for key, T_name in (("gimbal2camera", "T_base_cam"),
                        ("camera2optical", "T_cam_optical")):
        e = d[key]
        t = [float(e["translation"][k]) for k in ("x", "y", "z")]
        rpy = [float(v) for v in e["rotation_rpy"]]
        R = rpy_to_R(*rpy)
        out[T_name] = make_transform(R, t)
        out[key] = {"t": t, "rpy": rpy}
    return out
