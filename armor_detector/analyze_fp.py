# -*- coding: utf-8 -*-
"""
诊断地板反光误判：按空间位置去重后，打印每个候选位置的最高置信样本及其像素特征。

用法：
  python3 analyze_fp.py 0526.onnx ../data/original_video.mp4 240

改进（相对按 conf 取 topN）：
  YOLO 每个目标会产生一堆重叠候选，按 conf 排序时前 12 名可能全是同一组真目标，
  把低置信的误判位置挤掉。这里先按中心点网格去重（每 40px 一格），每格只留 conf 最高的，
  于是"车身""椅子""地板反光"各出一个代表，便于横向对比。

每个候选打印：
  - 置信度、中心、框宽高、宽高比、类别、颜色
  - 颜色头原始输出 r[9:13]
  - 框内（外扩 3px）高饱和红/蓝灯条像素比例、亮度均值、饱和度均值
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


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "0526.onnx"
    video = sys.argv[2] if len(sys.argv) > 2 else "../data/original_video.mp4"
    target = int(sys.argv[3]) if len(sys.argv) > 3 else 240

    net = cv2.dnn.readNetFromONNX(model)
    cap = cv2.VideoCapture(video)
    for _ in range(target + 1):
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

    confs = sigmoid(out[:, 8])
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    H, W = frame.shape[:2]

    # 先按 40px 网格去重：每格保留 conf 最高的那个候选
    best = {}
    for i in range(len(out)):
        if confs[i] < 0.3:
            continue
        r = out[i]
        xs = [(r[2*k] - dx) / scale for k in range(4)]
        ys = [(r[2*k+1] - dy) / scale for k in range(4)]
        cx, cy = int(np.mean(xs)), int(np.mean(ys))
        key = (cx // 40, cy // 40)
        if key not in best or confs[i] > best[key][0]:
            best[key] = (confs[i], i)

    items = sorted(best.values(), key=lambda t: -t[0])
    print("frame", target, " total candidates:", len(out),
          " distinct positions:", len(items))
    print("=" * 82)

    for conf, idx in items:
        r = out[idx]
        xs = [(r[2*k] - dx) / scale for k in range(4)]
        ys = [(r[2*k+1] - dy) / scale for k in range(4)]
        x0, x1 = int(min(xs)), int(max(xs))
        y0, y1 = int(min(ys)), int(max(ys))
        cx, cy = int(np.mean(xs)), int(np.mean(ys))
        bw, bh = x1 - x0, y1 - y0
        ratio = bw / (bh + 1e-6)
        color = int(np.argmax(r[9:13]))
        cls = int(np.argmax(r[13:22]))

        xa, xb = max(0, x0 - 3), min(W, x1 + 4)
        ya, yb = max(0, y0 - 3), min(H, y1 + 4)
        roi = hsv[ya:yb, xa:xb]
        if roi.size == 0:
            continue
        red = (((roi[:, :, 0] < 15) | (roi[:, :, 0] > 165)) &
               (roi[:, :, 1] > 150) & (roi[:, :, 2] > 180))
        blue = ((roi[:, :, 0] > 95) & (roi[:, :, 0] < 125) &
                (roi[:, :, 1] > 120) & (roi[:, :, 2] > 150))
        tot = roi.shape[0] * roi.shape[1]
        red_pct = 100.0 * red.sum() / tot
        blue_pct = 100.0 * blue.sum() / tot
        v_mean = float(roi[:, :, 2].mean())
        s_mean = float(roi[:, :, 1].mean())

        print("\nconf=%5.1f%% center=(%4d,%4d) box=%3dx%-3d ratio=%.2f "
              "cls=%d color=%d" %
              (conf * 100, cx, cy, bw, bh, ratio, cls, color))
        print("   color raw9..12 =", " ".join("%6.2f" % v for v in r[9:13]))
        print("   red%%=%.2f blue%%=%.2f  v_mean=%.1f s_mean=%.1f" %
              (red_pct, blue_pct, v_mean, s_mean))


if __name__ == "__main__":
    main()
