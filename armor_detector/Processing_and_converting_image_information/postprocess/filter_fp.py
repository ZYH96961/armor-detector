# -*- coding: utf-8 -*-
"""
【后处理·过滤】剔除两类实测误判（不属用户树的四大步，但是能用的必要补充）

背景（analyze_fp.py 在 frame 240 实测，4 个候选位置的对比）：
    真装甲板   颜色响应 +6.14/+6.45, 框内饱和度 s≈93~117
    椅子"3"字  颜色响应 +0.45（极弱）         → color.py 的 valid_color 已挡
    地板反光   颜色响应 +6.33（强），饱和度 35.9 → 本文件 valid_saturation 挡

为什么地板反光靠饱和度：
  它的颜色响应和真目标一样强（模型被骗了）、置信度也过线（51%），
  调阈值会连真目标一起误杀。唯一稳定区分的是框内饱和度：
  装甲板是黑底+白字+亮灯条（高饱和），地板反光是灰白（低饱和）。

做什么：
  valid_saturation() 统计框内 HSV 的 S 通道均值，低于阈值就判为反光丢弃。
"""

import numpy as np


def valid_saturation(hsv, pts, sat_min, H, W):
    """
    hsv:  原图的 HSV 图（cv2.COLOR_BGR2HSV）
    pts:  4x2 原图角点
    sat_min: 饱和度下限
    """
    if hsv is None or sat_min <= 0:
        return True
    x0, x1 = int(pts[:, 0].min()), int(pts[:, 0].max())
    y0, y1 = int(pts[:, 1].min()), int(pts[:, 1].max())
    # 外扩 3px 以覆盖细灯条
    xa, xb = max(0, x0 - 3), min(W, x1 + 4)
    ya, yb = max(0, y0 - 3), min(H, y1 + 4)
    roi = hsv[ya:yb, xa:xb]
    if roi.size == 0:
        return False
    # HSV 的 S 通道是 index 1
    return float(np.mean(roi[:, :, 1])) >= sat_min
