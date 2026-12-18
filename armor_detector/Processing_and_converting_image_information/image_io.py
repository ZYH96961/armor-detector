# -*- coding: utf-8 -*-
"""
【读入图像】数据流的起点：把磁盘上的视频/图片读成 OpenCV 的 BGR 矩阵。

为什么是 BGR：OpenCV 默认通道顺序是 BGR（历史遗留），网络要的是 RGB。
这里不做转换——转换是预处理 ③ 的职责，分层后每步只干一件事。
"""

import cv2


def open_video(path):
    """打开视频，返回 VideoCapture。调用方用 cap.read() 逐帧取 BGR 图。"""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise IOError("无法打开视频: %s" % path)
    return cap


def read_image(path):
    """读单张图片为 BGR 矩阵（离线调试单帧时用）。"""
    img = cv2.imread(path)
    if img is None:
        raise IOError("无法读取图片: %s" % path)
    return img
