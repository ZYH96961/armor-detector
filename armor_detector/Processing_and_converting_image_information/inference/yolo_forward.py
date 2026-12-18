# -*- coding: utf-8 -*-
"""
【网络推理】把预处理好的 blob 喂进 ONNX 模型，拿到原始输出。

做什么：
  readNetFromONNX 加载 0526.onnx，setInput + forward，输出重排成 [N, 22]。

为什么用 cv::dnn / cv2.dnn：
  ONNX 是跨框架通用格式，OpenCV 的 dnn 模块能直接读。
  注意本环境容器自带 OpenCV 4.5.4 太老，读不了 opset 19 的 ONNX（forward 崩在
  shape_utils.hpp）。实际能跑通的是新版 opencv-python 5.1（Python 侧），
  所以这条推理链路放在 Python 实现里。

输出 [N, 22] 的 22 列含义（后处理各文件据此拆分）：
  col 0~7   4 个角点 (x0,y0,x1,y1,x2,y2,x3,y3)，顺序 左上→左下→右下→右上
  col 8     置信度 logit（需 sigmoid）
  col 9~12  颜色 4 类得分（argmax，0=蓝 1=红）
  col 13~21 类别 9 类得分（argmax）
"""

import cv2


def load_net(onnx_path):
    net = cv2.dnn.readNetFromONNX(onnx_path)
    if net.empty():
        raise IOError("模型加载失败: %s" % onnx_path)
    return net


def forward(net, blob):
    """输入 [1,3,640,640] blob，输出 [N, 22] 二维数组。"""
    net.setInput(blob)
    out = net.forward()
    return out.reshape(-1, out.shape[-1])
