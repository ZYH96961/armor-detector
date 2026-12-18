# -*- coding: utf-8 -*-
"""
【后处理·去重】NMS：同一装甲板的多个重叠候选只保留置信度最高的一个。

为什么需要：
  anchor-free 检测头会对同一块装甲板吐出好几个高度重叠的框（实测一块板常出 3~6 个）。
  不 NMS 的话，PnP 会对同一装甲板解算多次，Foxglove 上看到一堆重叠框。

做什么：
  按置信度降序，依次保留，跳过与已保留框 IoU 超过阈值的框。
"""

import numpy as np


def nms(boxes, confs, iou_th):
    """boxes: N×4 (x0,y0,x1,y1)，confs: N，返回保留下标列表"""
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    area = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
    order = confs.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0, xx2 - xx1) * np.maximum(0, yy2 - yy1)
        iou = inter / (area[i] + area[order[1:]] - inter + 1e-6)
        order = order[1:][iou <= iou_th]
    return keep
