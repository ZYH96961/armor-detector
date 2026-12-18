# -*- coding: utf-8 -*-
"""
【预处理 ②】坐标映射：让后处理能把网络输出坐标可逆地还原回原图坐标。

做什么：
  保存预处理 ① 用的 scale / pad，提供一个 to_original() 做逆变换。

为什么必须有这一步（README 只写"除以 scale"是不完整的）：
  网络输出的角点坐标是在 640×640 画布上的，而真实图像只占画布中间一块，四周是黑边。
  还原公式是 (x - pad) / scale，两步缺一不可、顺序不能反：
      先减 pad：把点从"画布坐标系"挪回"图像内容坐标系"
      再除 scale：把缩小的图像放大回原始分辨率
  只除 scale 不减 pad，y 会整体偏移（实测偏约 30~190px），后面 PnP 直接废掉。

为什么放在预处理阶段记录：
  scale/pad 是预处理 ① 产生的，后处理要用。用一个对象把它俩打包传下去，
  避免全局散落，也让"缩放→还原"这一对操作可逆、可验证。
"""

import numpy as np


class CoordMap(object):
    """记录 画布→原图 的逆变换参数。"""
    def __init__(self, scale, pad_x, pad_y):
        self.scale = scale
        self.pad_x = pad_x
        self.pad_y = pad_y

    def to_original(self, pts):
        """
        把画布上的 N×2 角点还原到原图像素坐标。
        pts: [[x, y], ...]（640 画布坐标系）
        """
        out = np.array(pts, dtype=np.float32).copy()
        out[:, 0] = (out[:, 0] - self.pad_x) / self.scale
        out[:, 1] = (out[:, 1] - self.pad_y) / self.scale
        return out
