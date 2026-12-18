# -*- coding: utf-8 -*-
"""
打印模型原始输出的 22 列，定位类别/颜色解析是否正确。

用法：
  python3 debug_output.py 0526.onnx ../data/original_video.mp4 [frame_index]

看什么：
  对每个候选框，程序会按三种假设解析类别 argmax：
    A = r[13:22]  （README 写法，颜色 9..12，类别 13..21）
    B = r[12:21]  （假设颜色只占 9..11，类别提前一列）
    C = r[11:20]  （假设颜色只占 9..10）
  装甲板上印的数字是几，正确的假设就应该解析出那个 class_id
  （label.txt: class_id 2 = "3"）。
"""

import sys
import cv2
import numpy as np


def letterbox(src, T=640):
    h, w = src.shape[:2]
    scale = min(T / w, T / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    rs = cv2.resize(src, (nw, nh))
    canvas = np.zeros((T, T, 3), dtype=src.dtype)
    dx, dy = (T - nw) // 2, (T - nh) // 2
    canvas[dy:dy + nh, dx:dx + nw] = rs
    return canvas, scale, dx, dy


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "0526.onnx"
    video = sys.argv[2] if len(sys.argv) > 2 else "../data/original_video.mp4"
    target = int(sys.argv[3]) if len(sys.argv) > 3 else 0

    net = cv2.dnn.readNetFromONNX(model)
    cap = cv2.VideoCapture(video)
    for i in range(target + 1):
        ok, frame = cap.read()
        if not ok:
            print("frame index out of range")
            return
    cap.release()

    lb, scale, dx, dy = letterbox(frame)
    blob = cv2.dnn.blobFromImage(lb, 1.0 / 255, (640, 640), None,
                                  swapRB=True, crop=False)
    net.setInput(blob)
    out = net.forward().reshape(-1, 22)
    print("frame", target, "total candidates:", len(out))

    def sigmoid(x):
        return 1.0 / (1.0 + np.exp(-x))

    # 按列 8 的 sigmoid 置信度排序，取 top 8
    order = np.argsort(sigmoid(out[:, 8]))[::-1][:8]
    for rank, idx in enumerate(order):
        r = out[idx]
        conf = sigmoid(r[8])
        if conf < 0.3:
            continue
        cA = int(np.argmax(r[13:22]))
        cB = int(np.argmax(r[12:21]))
        cC = int(np.argmax(r[11:20]))
        colA = int(np.argmax(r[9:13]))
        colB = int(np.argmax(r[9:12]))
        # 还原后的角点中心（大致位置）
        cx = np.mean([(r[2*k] - dx) / scale for k in range(4)])
        cy = np.mean([(r[2*k+1] - dy) / scale for k in range(4)])
        print("\n--- candidate #%d  conf=%.1f%%  center=(%.0f,%.0f)" %
              (rank, conf * 100, cx, cy))
        print("  8  conf logit       = %.3f" % r[8])
        print("  9..21 full          =", " ".join("%.2f" % v for v in r[9:22]))
        print("  color A r[9:13]     =", colA, " B r[9:12] =", colB,
              " raw9..12 =", " ".join("%.2f" % v for v in r[9:13]))
        print("  class  A r[13:22]   =", cA, " B r[12:21] =", cB,
              " C r[11:20] =", cC)
        # 角点还原后的宽高（装甲板宽高比约 2.5:1，且尺寸有物理约束）
        xs = [(r[2*k] - dx) / scale for k in range(4)]
        ys = [(r[2*k+1] - dy) / scale for k in range(4)]
        print("  box w=%.0f h=%.0f ratio=%.2f" %
              (max(xs) - min(xs), max(ys) - min(ys),
               (max(xs) - min(xs)) / (max(ys) - min(ys) + 1e-6)))


if __name__ == "__main__":
    main()
