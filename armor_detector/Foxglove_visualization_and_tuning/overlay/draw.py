# -*- coding: utf-8 -*-
"""
【图像叠加】在视频帧上画检测角点(绿)/重投影点(红)/误差连线/目标ID与距离。

做什么：
  draw_scene() 输入一帧 BGR 图 + scene dict，输出画好标注的 BGR 图：
    绿框+绿点 —— 检测角点（阶段2 输出）
    红框+红点 —— 重投影点（用 rvec/tvec 投回，阶段4）
    黄虚线    —— 同角点的检测↔重投影误差连线（肉眼核对齐程度）
    文字      —— 目标序号 / 类别 / 距离 / 重投影误差

为什么：
  Foxglove 的 Image 面板只显示像素，3D Marker 显示空间位姿。把角点/重投影画进
  同一张图，学生能在一屏里直接看到"绿红是否重合"——这是阶段6验收最直观的证据。

输入输出：
  draw_scene(img_bgr, scene) -> BGR ndarray（原地不改传入图的副本语义：返回 copy）
"""

import cv2
import numpy as np

GREEN = (60, 235, 80)    # BGR 检测
RED = (70, 70, 245)      # BGR 重投影
YELLOW = (60, 230, 240)  # BGR 误差线
WHITE = (240, 240, 240)


def _pts(arr):
    return np.asarray(arr, dtype=np.float64).reshape(4, 2).astype(int)


def draw_scene(img, scene):
    """把 scene 的角点/重投影/误差画到图上，返回新图。"""
    out = img.copy() if img is not None else np.zeros(
        (scene["image_wh"][1] or 480, scene["image_wh"][0] or 640, 3), dtype=np.uint8)

    for t in scene.get("targets", []):
        det = _pts(t["corners"]) if t.get("corners") else None
        pro = _pts(t["reproj"]) if t.get("reproj") else None

        if det is not None:
            cv2.polylines(out, [det], True, GREEN, 2, cv2.LINE_AA)
            for x, y in det:
                cv2.circle(out, (int(x), int(y)), 3, GREEN, -1, cv2.LINE_AA)
        if pro is not None:
            cv2.polylines(out, [pro], True, RED, 2, cv2.LINE_AA)
            for x, y in pro:
                cv2.circle(out, (int(x), int(y)), 3, RED, -1, cv2.LINE_AA)
        if det is not None and pro is not None:
            for a, b in zip(det, pro):
                cv2.line(out, tuple(a), tuple(b), YELLOW, 1, cv2.LINE_AA)

        anchor = det[0] if det is not None else np.array([10, 20])
        txt = "T%d cls%s dist=%.2fm err=%.2fpx" % (
            t.get("armor", 0), t.get("cls", 0), t.get("dist", 0.0), t.get("err_max", 0.0))
        cv2.putText(out, txt, (int(anchor[0]), max(16, int(anchor[1]) - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, WHITE, 1, cv2.LINE_AA)

    cv2.putText(out, "frame %d  green=detect  red=reproj  yellow=err" % scene["frame"],
                (10, out.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, WHITE, 1, cv2.LINE_AA)
    return out
