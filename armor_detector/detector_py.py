# -*- coding: utf-8 -*-
"""
Python 版装甲板检测（用新版 OpenCV 直接读 ONNX，绕开 C++ 4.5.4 的算子兼容问题）

用途：
  - 验证 ONNX 模型本身能正常推理、输出结构正确
  - 如果它能跑通而 C++ 4.5.4 崩，说明是 OpenCV 版本问题，不是模型问题

依赖：
  pip install opencv-python-headless numpy

运行：
  python3 detector_py.py 0526.onnx ../data/original_video.mp4
  python3 detector_py.py 0526.onnx ../data/original_video.mp4 0.5 60 shots
  # 参数依次：模型 视频 置信度阈值 每隔N帧存图 输出目录 框内饱和度下限(挡地板反光,默认60,0=关闭)
  # 误判过滤内置两类（见 detect() 注释）：颜色响应强度挡椅子误判，饱和度挡地板反光。
"""

import sys
import os
import cv2
import numpy as np

# 注意：模型输出的类别 index 是 1-based（index 0 = 背景/未使用，index 3 对应数字"3"）。
# 诊断证据：装甲板上印"3"，r[13:22] 的 argmax 恰好是 3；若按 0-based 查表会错显示成"4"。
# 因此列表首位放占位符，让 CLASSES[cls] 直接用模型输出的 index 查表。
CLASSES = ["bg", "1", "2", "3", "4", "5", "outpost", "sentry", "base"]


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def letterbox(src, T=640):
    """等比缩放 + 补 0，返回 (画布, scale, pad_x, pad_y)"""
    h, w = src.shape[:2]
    scale = min(T / w, T / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    rs = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.zeros((T, T, 3), dtype=src.dtype)
    dx, dy = (T - nw) // 2, (T - nh) // 2
    canvas[dy:dy + nh, dx:dx + nw] = rs
    return canvas, scale, dx, dy


def nms(boxes, confs, iou_th):
    """boxes: N x 4 (x0,y0,x1,y1)，confs: N"""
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


def detect(net, bgr, conf_th=0.5, iou_th=0.5,
           color_resp_min=3.0, sat_min=60.0):
    """检测装甲板，含两类基于实测数据的误判过滤。

    误判过滤（frame 240 实测，analyze_fp.py 打印原始输出得到）：
      真装甲板 : 颜色响应 +6.14/+6.45, 框内饱和度 s_mean=93~117
      椅子误判 : 颜色响应 +0.45（弱）    -> 用 color_resp_min 挡
      地板反光 : 饱和度 35.9（灰白）     -> 用 sat_min 挡
    这两条都是图像/输出层面的物理特征，比位置过滤更本质，不误伤真目标。
    设成 None 可分别关闭。
    """
    lb, scale, dx, dy = letterbox(bgr)
    # blobFromImage 一次完成 BGR->RGB、/255、HWC->CHW
    blob = cv2.dnn.blobFromImage(lb, 1.0 / 255, (640, 640),
                                  None, swapRB=True, crop=False)
    net.setInput(blob)
    out = net.forward()
    out = out.reshape(-1, out.shape[-1])          # [N, 22]
    if out.shape[1] < 22:
        return []

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV) if sat_min else None
    H, W = bgr.shape[:2]

    cand = []
    for r in out:
        conf = float(sigmoid(r[8]))
        if conf < conf_th:
            continue
        pts = np.array([[(r[2*k] - dx) / scale, (r[2*k+1] - dy) / scale]
                        for k in range(4)], dtype=np.float32)

        color_raw = r[9:13]
        color = int(np.argmax(color_raw))
        color_resp = float(np.max(color_raw))
        # 判据1：颜色合法性——README 定义颜色只有 0=蓝 / 1=红。
        if color not in (0, 1):
            continue
        # 判据2：颜色响应强度——真装甲板 +6 左右，椅子误判仅 +0.45。
        if color_resp_min is not None and color_resp < color_resp_min:
            continue

        # 判据3：框内饱和度——装甲板黑底+亮条 s≈93~117，地板反光灰白 s≈36。
        if hsv is not None:
            x0, x1 = int(pts[:, 0].min()), int(pts[:, 0].max())
            y0, y1 = int(pts[:, 1].min()), int(pts[:, 1].max())
            xa, xb = max(0, x0 - 3), min(W, x1 + 4)
            ya, yb = max(0, y0 - 3), min(H, y1 + 4)
            roi = hsv[ya:yb, xa:xb]
            if roi.size == 0 or float(np.mean(roi[:, :, 1])) < sat_min:
                continue

        cls = int(np.argmax(r[13:22]))
        cand.append((pts, conf, cls, color))

    if not cand:
        return []

    confs = np.array([c[1] for c in cand])
    pts_all = np.array([c[0] for c in cand])        # N x 4 x 2
    bx = np.stack([pts_all[:, :, 0].min(1), pts_all[:, :, 1].min(1),
                   pts_all[:, :, 0].max(1), pts_all[:, :, 1].max(1)], axis=1)
    keep = nms(bx, confs, iou_th)
    return [cand[i] for i in keep]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    model = sys.argv[1]
    video = sys.argv[2]
    conf_th = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    every = int(sys.argv[4]) if len(sys.argv) > 4 else 0     # 0 = 不存图
    outdir = sys.argv[5] if len(sys.argv) > 5 else "shots"
    sat_min = float(sys.argv[6]) if len(sys.argv) > 6 else 60.0  # 框内饱和度下限（挡地板反光）

    print("[1] loading", model)
    net = cv2.dnn.readNetFromONNX(model)
    if net.empty():
        print("FAILED to load model")
        sys.exit(1)
    print("[2] loaded OK")

    if every > 0:
        os.makedirs(outdir, exist_ok=True)

    cap = cv2.VideoCapture(video)
    idx = 0
    total_armors = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        armors = detect(net, frame, conf_th, sat_min=sat_min)
        total_armors += len(armors)
        vis = frame.copy()
        for pts, conf, cls, color in armors:
            p = pts.astype(int)
            cv2.polylines(vis, [p], True, (0, 255, 0), 2)
            name = CLASSES[cls] if 0 <= cls < len(CLASSES) else str(cls)
            label = "%s/%s %.0f%%" % (name, "R" if color == 1 else "B", conf * 100)
            cv2.putText(vis, label, tuple(p[0]), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 0, 255), 2)
        print("frame %d: %d armors" % (idx, len(armors)))
        if every > 0 and idx % every == 0:
            cv2.imwrite(os.path.join(outdir, "frame_%04d.jpg" % idx), vis)
        idx += 1
        # headless OpenCV 没有 GUI，waitKey 会抛异常，不调用它。
        # 停止方式：Ctrl+C（若 every>0，存图已保存到 shots/）

    cap.release()
    print("[done] %d frames, %d detections total" % (idx, total_armors))


if __name__ == "__main__":
    main()
