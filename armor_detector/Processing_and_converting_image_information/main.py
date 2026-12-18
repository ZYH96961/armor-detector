
from phase_log import get_logger, STAGE_DETECT  # noqa: E402
log = get_logger(STAGE_DETECT, "main")

# -*- coding: utf-8 -*-
"""
主程序（树状结构的根）——串联：读入图像 → 预处理 → 网络推理 → 后处理 → 可视化输出

目录树（每个节点对应一个 .py 文件）：
    main.py                     根：流程总控
    ├── config.py               全局参数（阈值、类别表、尺寸）
    ├── image_io.py             【读入图像】
    ├── preprocess/             【预处理】
    │   ├── letterbox.py        ① 等比缩放+补边：满足网络固定输入 640×640，且不拉伸变形
    │   ├── coord_map.py        ② 坐标映射：记录 scale/pad，提供可逆还原 (x-pad)/scale
    │   └── to_blob.py          ③ BGR→RGB、/255、HWC→CHW、组 NCHW blob
    ├── inference/              【网络推理】
    │   └── yolo_forward.py     readNetFromONNX + forward → [1, N, 22]
    └── postprocess/            【后处理】
        ├── confidence.py       ① 置信度：col 8 做 sigmoid + 阈值
        ├── corner.py           ② 4 角点：col 0~7 + 坐标还原
        ├── color.py            ③ 颜色：col 9~12 argmax → 蓝/红（敌我识别）
        ├── classify.py         ④ 类别：col 13~21 argmax → 装甲板类型
        ├── filter_fp.py        过滤：剔除椅子误判（颜色响应弱）与地板反光（饱和度低）
        └── nms.py              去重：同一装甲板的重叠框只留一个

运行（在 model/ 目录内）：
    python3 Processing_and_converting_image_information/main.py 0526.onnx ../data/original_video.mp4 0.5 60 shots
"""

import sys
import os
import cv2
import numpy as np

from config import CONF_TH, IOU_TH, SAT_MIN, COLOR_RESP_MIN, show_help
from image_io import open_video
from preprocess.letterbox import letterbox
from preprocess.coord_map import CoordMap
from preprocess.to_blob import to_blob
from inference.yolo_forward import load_net, forward
from postprocess.confidence import sigmoid, confidence
from postprocess.corner import parse_corners
from postprocess.color import parse_color, valid_color
from postprocess.classify import parse_class, class_name
from postprocess.filter_fp import valid_saturation
from postprocess.nms import nms


class Armor(object):
    """后处理的输出产物：类别 / 颜色 / 置信度 / 4 角点"""
    def __init__(self, pts, conf, cls, color, cls_name):
        self.pts = pts            # 4x2 float32，原图像素坐标
        self.conf = conf          # 0~1
        self.cls = cls            # class index（1-based）
        self.color = color        # 0=蓝 1=红
        self.cls_name = cls_name  # "3" / "outpost" ...


def detect(net, bgr, conf_th=CONF_TH, sat_min=SAT_MIN,
           color_resp_min=COLOR_RESP_MIN):
    """核心检测：把一帧 BGR 图 → 装甲板列表。逐行对应目录树。"""
    # ── 预处理 ① ②：等比缩放补边，同时拿到坐标映射参数 ──
    canvas, cmap = letterbox(bgr)
    # ── 预处理 ③：转成网络认识的输入张量 ──
    blob = to_blob(canvas)
    # ── 网络推理：得到 [N, 22] ──
    raw = forward(net, blob)
    if raw.shape[1] < 22:
        return []

    # 饱和度图（可选，用于剔除地板反光）
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV) if sat_min else None
    H, W = bgr.shape[:2]

    cand = []
    for r in raw:
        # ── 后处理 ① 置信度 ──
        conf = confidence(r)
        if conf < conf_th:
            continue
        # ── 后处理 ② 4 角点（含坐标还原）──
        pts = parse_corners(r, cmap)
        # ── 后处理 ③ 颜色 + 敌我识别 ──
        color, color_resp = parse_color(r)
        if not valid_color(color, color_resp, color_resp_min):
            continue
        # ── 过滤：地板反光（饱和度低）──
        if hsv is not None and not valid_saturation(hsv, pts, sat_min, H, W):
            continue
        # ── 后处理 ④ 类别 ──
        cls = parse_class(r)
        cand.append((pts, conf, cls, color))

    if not cand:
        return []

    # ── 去重：NMS ──
    confs = np.array([c[1] for c in cand])
    pts_all = np.array([c[0] for c in cand])
    bx = np.stack([pts_all[:, :, 0].min(1), pts_all[:, :, 1].min(1),
                   pts_all[:, :, 0].max(1), pts_all[:, :, 1].max(1)], axis=1)
    keep = nms(bx, confs, IOU_TH)

    return [Armor(cand[i][0], cand[i][1], cand[i][2], cand[i][3],
                  class_name(cand[i][2])) for i in keep]


def main():
    if len(sys.argv) < 3:
        show_help()
        return
    model = sys.argv[1]
    video = sys.argv[2]
    conf_th = float(sys.argv[3]) if len(sys.argv) > 3 else CONF_TH
    every = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    outdir = sys.argv[5] if len(sys.argv) > 5 else "shots"
    sat_min = float(sys.argv[6]) if len(sys.argv) > 6 else SAT_MIN

    log.info("[1] load model: %s" % (model))
    net = load_net(model)
    if every > 0:
        os.makedirs(outdir, exist_ok=True)

    cap = open_video(video)
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        armors = detect(net, frame, conf_th, sat_min)
        vis = frame.copy()
        for a in armors:
            p = a.pts.astype(int)
            cv2.polylines(vis, [p], True, (0, 255, 0), 2)
            label = "%s/%s %.0f%%" % (
                a.cls_name, "R" if a.color == 1 else "B", a.conf * 100)
            cv2.putText(vis, label, tuple(p[0]), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 0, 255), 2)
        if every > 0 and idx % every == 0:
            cv2.imwrite(os.path.join(outdir, "frame_%04d.jpg" % idx), vis)
        log.info("frame %d: %d armors" % (idx, len(armors)))
        idx += 1
    cap.release()
    log.info("[done] %d frames" % idx)


if __name__ == "__main__":
    main()
