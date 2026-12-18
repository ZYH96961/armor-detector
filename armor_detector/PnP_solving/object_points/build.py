# -*- coding: utf-8 -*-
"""
【物点】构造装甲板 3D 物点（坑 2）。

做什么：
  在装甲板平面 z=0、中心原点，x 向右（灯条连线）、y 向上，
  按指定顺序给出 4 个角点 (4x3)。

为什么：
  YOLO 输出 col 0..7 的顺序是 左上→左下→右下→右上，物点必须同序，
  否则 PnP 把左上看成右上，解出的姿态绕光轴错 180°（距离可能仍近似，
  但法向反了，阶段 5 坐标转换会错）。yaml 里的枚举顺序是右上起逆时针，
  照抄就错——literal 选项专门用于课堂演示这个反例。

输入输出：
  object_points(w, h, order="tl_bl_br_tr") -> (4,3) np.float64
    order: tl_bl_br_tr（默认，正确）/ literal（yaml 枚举顺序，反例）
"""

import numpy as np


def object_points(w, h, order="tl_bl_br_tr"):
    """装甲板 4 个物点，按 order 排列返回 (4,3)。"""
    corners = {
        "tl": (-w / 2.0, +h / 2.0, 0.0),  # 左上
        "bl": (-w / 2.0, -h / 2.0, 0.0),  # 左下
        "br": (+w / 2.0, -h / 2.0, 0.0),  # 右下
        "tr": (+w / 2.0, +h / 2.0, 0.0),  # 右上
    }
    if order == "tl_bl_br_tr":
        keys = ["tl", "bl", "br", "tr"]
    elif order == "literal":
        keys = ["tr", "tl", "bl", "br"]  # yaml 枚举顺序（反例）
    else:
        raise ValueError("未知物点顺序: %s" % order)
    return np.array([corners[k] for k in keys], dtype=np.float64)
