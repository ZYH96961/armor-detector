# -*- coding: utf-8 -*-
"""
【后处理 ②】4 角点：用 col 0~7 定位装甲板的四个角。

做什么：
  取输出前 8 个数组成 4 个 (x,y)，再用预处理 ② 的 CoordMap 还原到原图坐标。

为什么是 4 个角点而不是矩形框：
  装甲板在画面里是透视变形的四边形（车在侧面时是斜的），不是正矩形。
  输出 4 个角点才能贴合四边形的真实形状——这也是 PnP 求位姿需要的 2D 点。

角点顺序（关键，PnP 物点必须按同序对应）：
  左上 → 左下 → 右下 → 右上

为什么要坐标还原：
  网络输出的坐标在 640 画布上，必须 (x-pad)/scale 还原回原图，
  否则画框和 PnP 全错。还原逻辑封装在 coord_map.py，这里只调用。
"""

import numpy as np


def parse_corners(r, cmap):
    """
    r:     单行 22 维输出，前 8 列是角点
    cmap:  预处理 ② 产生的 CoordMap
    返回:  4x2 float32，原图像素坐标
    """
    # col 0~7 两两成 (x, y)，共 4 点
    pts_on_canvas = np.array(
        [[r[2 * k], r[2 * k + 1]] for k in range(4)], dtype=np.float32)
    # 调用坐标映射做 (x-pad)/scale 还原
    return cmap.to_original(pts_on_canvas)
