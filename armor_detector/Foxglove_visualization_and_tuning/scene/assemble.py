# -*- coding: utf-8 -*-
"""
【场景 ②】把一帧的图像 + 检测角点 + 重投影点 + 目标 base 位姿对齐成 Scene。

做什么：
  build_object_points() 按装甲板尺寸构造 4 个 3D 物点（顺序同角点：左上/左下/右下/右上）
  assemble_frame() 用阶段4的 K/D + rvec/tvec 重投影得到"红点"，与检测"绿点"逐帧对齐，
                   再挂上阶段5的 base 系位置/四元数，产出一个可序列化的 scene dict。

为什么：
  验收要求"图像/角点/重投影/TF/目标位置同步显示且一致"。数据必须同一帧、同一目标
  一一对应。重投影点不另存文件，而是用 rvec/tvec 当场投回——这样调 pnp_method 参数
  后能立即看到红框变化，供实时调参演示。

输入输出：
  assemble_frame(frame, img, corners, pnp_rows, target_rows, K, D) -> dict
  scene 结构见 docstring 末尾，纯 JSON 可序列化（numpy 已转 list/float）。
"""

import numpy as np
import cv2


def build_object_points(w, h):
    """装甲板 4 物点，z=0 中心原点，顺序 左上→左下→右下→右上（同检测角点）。"""
    w, h = float(w), float(h)
    return np.array([[-w / 2, +h / 2, 0.0],
                     [-w / 2, -h / 2, 0.0],
                     [+w / 2, -h / 2, 0.0],
                     [+w / 2, +h / 2, 0.0]], dtype=np.float64)


def _at(rows, idx):
    """按同帧出现顺序取目标行；越界返回 None。

    为什么不用 armor 做键：离线 --corners 产物把同帧多目标的 armor 列全写成 0，
    armor 键会冲突、第二个目标取不到解算结果（阶段5踩过同样的坑）。
    """
    return rows[idx] if rows is not None and idx < len(rows) else None


def assemble_frame(frame, img, corners, pnp_rows, target_rows, K, D):
    """
    组装一帧场景。

    参数：
      frame       int 帧号
      img         BGR ndarray 或 None（无视频时只产数据不出图）
      corners     list[pts(4,2)] 检测角点（绿）
      pnp_rows    list[dict] 阶段4该帧目标（tx/ty/tz/rx/ry/rz/w/h/err_*）
      target_rows list[dict] 阶段5该帧目标（px/py/pz/qx..qw）
      K, D        3x3 / 1x5 相机内参（已换算到视频分辨率）

    返回 scene dict：
      {frame, image_wh, targets:[{armor, cls, color, corners, reproj,
        err_mean, err_max, dist, pos_base, quat}]}
    """
    wh = [int(img.shape[1]), int(img.shape[0])] if img is not None else [0, 0]

    targets = []
    for idx, pts in enumerate(corners or []):
        # 角点/pnp/target 三者按同帧出现顺序一一对应（都来自同一次 detect 的输出顺序）
        pnp = _at(pnp_rows, idx)
        tgt = _at(target_rows, idx)
        pts = np.asarray(pts, dtype=np.float64).reshape(4, 2)

        reproj, err_mean, err_max = [], 0.0, 0.0
        if pnp is not None:
            obj = build_object_points(pnp["w"], pnp["h"])
            rvec = np.array([float(pnp["rx"]), float(pnp["ry"]), float(pnp["rz"])])
            tvec = np.array([float(pnp["tx"]), float(pnp["ty"]), float(pnp["tz"])])
            proj, _ = cv2.projectPoints(obj, rvec, tvec, K, D)
            proj = proj.reshape(4, 2)
            e = np.linalg.norm(pts - proj, axis=1)
            reproj = [[round(float(x), 2), round(float(y), 2)] for x, y in proj]
            err_mean = float(e.mean())
            err_max = float(e.max())

        targets.append({
            "armor": idx,
            "cls": int(pnp["cls"]) if pnp else 0,
            "color": int(pnp["color"]) if pnp else 0,
            "corners": [[round(float(x), 2), round(float(y), 2)] for x, y in pts],
            "reproj": reproj,
            "err_mean": round(err_mean, 3),
            "err_max": round(err_max, 3),
            "dist": round(float(pnp["dist"]), 4) if pnp else 0.0,
            "pos_base": ([round(float(tgt[k]), 4) for k in ("px", "py", "pz")]
                         if tgt else [0.0, 0.0, 0.0]),
            "quat": ([round(float(tgt[k]), 6) for k in ("qx", "qy", "qz", "qw")]
                     if tgt else [0.0, 0.0, 0.0, 1.0]),
        })
    return {"frame": int(frame), "image_wh": wh, "targets": targets}
