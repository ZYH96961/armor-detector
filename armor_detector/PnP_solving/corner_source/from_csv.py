# -*- coding: utf-8 -*-
"""
【角点来源 ②-B】从离线角点 CSV 读角点（无 onnx/视频时验证算法用）。

做什么：
  读 CSV 的 frame,cls,color,x0..y3 列，产出 (帧号, 类别, 颜色, pts4x2)。
  角点顺序：左上、左下、右下、右上（对应 YOLO 输出 col 0..7）。

为什么：
  解算链路的验证不该依赖模型推理。离线喂一组角点，就能单独核对 PnP、
  重投影、分辨率换算是否正确；也方便课堂演示反例。

输入输出：
  iter_corners(csv_path) -> yield (frame:int, cls:int, color:int, pts(4,2))
"""

import csv
import numpy as np


def iter_corners(csv_path):
    """逐行产出 (frame, cls, color, pts4x2)。"""
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            pts = np.array([[float(r["x%d" % k]), float(r["y%d" % k])]
                            for k in range(4)], dtype=np.float64)
            yield int(r["frame"]), int(r["cls"]), int(r.get("color", 0)), pts
