# -*- coding: utf-8 -*-
"""
【场景 ①】读取阶段 4/5 的结果文件，按 frame 建索引。

做什么：
  load_pnp()     读 pnp_results.csv   → {frame: [目标行...]}
  load_targets() 读 target_base.csv   → {frame: [base 系目标行...]}
  load_corners() 读 corners_example.csv → {frame: [4角点...]}
  grab_frames()  从视频里取指定帧的 BGR 图像 → {frame: ndarray}

为什么：
  阶段 6 不重复检测/PnP 解算，而是复用前面阶段算好的结果做可视化。
  按 frame 建索引后，图像/角点/重投影/目标位姿能"同一帧对齐"，
  这正是验收点"同步显示且一致"的数据基础。

输入输出：
  load_*(path) -> dict[frame, list]；grab_frames(video, frames) -> dict[frame, BGR ndarray]
"""

import os
from config import read_csv, resolve_input


def _group_by_frame(path, key="frame"):
    out = {}
    for r in read_csv(resolve_input(path)):
        out.setdefault(int(r[key]), []).append(r)
    return out


def load_pnp(path):
    """读 pnp_results.csv → {frame: [目标行]}（含 tx/ty/tz/rx/ry/rz/err_*）。"""
    return _group_by_frame(path)


def load_targets(path):
    """读 target_base.csv → {frame: [base 系目标行]}（含 px/py/pz/四元数/误差）。"""
    return _group_by_frame(path)


def load_corners(path):
    """
    读角点 CSV → {frame: [pts(4,2)...]}。
    表头 x0,y0,x1,y1,x2,y2,x3,y3；顺序 左上→左下→右下→右上。
    """
    out = {}
    for r in read_csv(resolve_input(path)):
        pts = [[float(r["x%d" % i]), float(r["y%d" % i])] for i in range(4)]
        out.setdefault(int(r["frame"]), []).append(pts)
    return out


def grab_frames(video, frames):
    """
    从视频抽帧 → {frame: BGR ndarray}。视频不存在时返回空 dict（离线自检可无视频）。
    """
    import cv2
    video = resolve_input(video) if video else video
    if not video or not os.path.isfile(video):
        return {}
    cap = cv2.VideoCapture(video)
    out = {}
    try:
        for f in frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
            ok, img = cap.read()
            if ok:
                out[int(f)] = img
    finally:
        cap.release()
    return out
