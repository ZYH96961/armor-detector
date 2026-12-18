# -*- coding: utf-8 -*-
"""
【预处理 ①】等比缩放 + 补边：满足网络固定输入 640×640，且不拉伸变形。

做什么：
  把任意尺寸的 BGR 图，按 min(640/w, 640/h) 等比缩小，四周补 0（黑边）到 640×640。

为什么不等比拉伸、非要 letterbox：
  原视频 1624×1240，直接 resize 到 640×640 会让 x 缩 0.394、y 缩 0.516——
  装甲板被压扁。后续 PnP 用的是真实物理尺寸（0.135×0.055 m）的物点，
  图被压变形后，2D 角点和 3D 物点就不再是同一个几何体，solvePnP 必然解错。
  等比缩放保持形状，黑边区域不影响卷积检测（模型没见过黑色装甲板）。

输出：
  canvas   640×640 的画布
  cmap     CoordMap：记录 scale / pad_x / pad_y，供后处理把坐标还原回原图
"""

import cv2
import numpy as np
from preprocess.coord_map import CoordMap
from config import INPUT_SIZE


def letterbox(src, T=INPUT_SIZE):
    h, w = src.shape[:2]
    scale = min(float(T) / w, float(T) / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    rs = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.zeros((T, T, 3), dtype=src.dtype)
    dx, dy = (T - nw) // 2, (T - nh) // 2
    canvas[dy:dy + nh, dx:dx + nw] = rs
    # pad 取偶数居中；若 nw/nh 为奇数，中心会有 0.5px 偏差，这里忽略（<1px）。
    return canvas, CoordMap(scale=scale, pad_x=float(dx), pad_y=float(dy))
