# -*- coding: utf-8 -*-
"""
【预处理 ③】把 OpenCV 图像转成网络认识的张量（blob）。

做什么：
  用 cv2.dnn.blobFromImage 一次完成四件事：
      1) BGR → RGB       （swapRB=True）——通道顺序对齐训练时的 RGB
      2. 乘 1/255         ——像素值从 0~255 归一化到 0~1
      3. HWC → CHW        ——内存布局从 [高,宽,通道] 变成 [通道,高,宽]
      4. 加 batch 维       → NCHW，形状 [1, 3, 640, 640]

为什么必须用这个函数而不是手写：
  这四步恰好是 blobFromImage 内部一次完成的，手写容易漏、且顺序易错。
  注意：它内部虽然也能 resize，但那是直接拉伸——所以必须先经过 letterbox ①，
  这里传进去的已经是 640×640 的等比画布，crop=False 保证不再二次裁剪。

为什么 BGR→RGB 不能省：
  OpenCV 读进来是 BGR，YOLO 训练用 RGB。不换通道，红蓝装甲板颜色分类全反。
"""

import cv2
from config import INPUT_SIZE


def to_blob(canvas):
    """640×640 BGR 画布 → [1,3,640,640] NCHW float32 blob。"""
    return cv2.dnn.blobFromImage(
        canvas,
        scalefactor=1.0 / 255,       # /255：0~255 uint8 → 0~1 float
        size=(INPUT_SIZE, INPUT_SIZE),
        mean=None,                    # 不做均值减法
        swapRB=True,                  # BGR → RGB
        crop=False                    # 已 letterbox，不要再裁剪
    )
