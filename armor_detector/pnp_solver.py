#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
阶段 4：PnP 解算 + 重投影验证

做什么：
  读 6mm 相机内参 K/D 与装甲板物理尺寸，把检测节点给出的 4 个 2D 角点
  用 cv2.solvePnP 解成相机坐标系下的 3D 位姿 (rvec, tvec)，再把 3D 物点
  重投影回图像，与检测角点比对，输出逐目标的重投影误差与距离。

为什么：
  检测只告诉你"图上有个四边形"，不知道它多远、朝哪。PnP 用已知的物理尺寸
  （装甲板 0.135/0.225 x 0.055 m）把像素换算成米，得到目标在相机系的位置，
  这是自动瞄准测距与后续 TF 发布的基础。

输入输出：
  输入 A：--model 0526.onnx --video original_video.mp4 --frames 0,60,120
          脚本内部调用 detector_py.detect 拿角点（不需要你先跑检测）。
  输入 B：--corners corners.csv（离线角点，列见 --help，便于无 onnx 时验证算法）。
  输出：  pnp_results.csv（逐目标 rvec/tvec/距离/重投影误差）
          pnp_shots/frame_XXXX.jpg（绿=检测角点，红=重投影角点，一一叠对）

运行（在 armor_detector/ 目录）：
  python3 pnp_solver.py --selftest
  python3 pnp_solver.py 0526.onnx ../data/original_video.mp4 --frames 0,60,120,240,300
  python3 pnp_solver.py --corners corners.csv

两个必须注意的坑（详见 README 阶段 4 章节）：
  1. 内参标定在 1440x1080，视频是 1624x1240，K 的主点/焦距必须换算到视频分辨率；
  2. 物点顺序必须与检测角点"左上→左下→右下→右上"一一对应，不能照抄 yaml 里的枚举顺序。
"""

import os
import sys
import csv
import math
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------------------
# 配置读取（config 目录按 Windows 源 / WSL 容器两种布局自动探测）
# ---------------------------------------------------------------------------
def find_config_dir():
    """返回包含 camera_intrinsics_6mm.yaml 的目录。"""
    candidates = [
        os.path.join(HERE, "..", "official_data", "config"),  # Windows 源布局
        os.path.join(HERE, "..", "config"),                    # WSL model/ 旁
        os.path.join(HERE, "config"),
        os.path.join(os.getcwd(), "config"),
    ]
    for c in candidates:
        if os.path.isfile(os.path.join(c, "camera_intrinsics_6mm.yaml")):
            return os.path.abspath(c)
    raise FileNotFoundError("找不到 camera_intrinsics_6mm.yaml，请用 --config-dir 指定")


def load_yaml(path):
    import yaml  # 延迟导入：--help / --selftest 前的纯语法阶段不依赖第三方包
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_intrinsics(config_dir, lens="6mm"):
    """读 camera_intrinsics_<lens>.yaml → (K 3x3, D 1x5, (标标定宽, 标定高))"""
    import numpy as np
    d = load_yaml(os.path.join(config_dir, "camera_intrinsics_%s.yaml" % lens))
    K = np.array(d["camera_matrix"]["data"], dtype=np.float64).reshape(3, 3)
    D = np.array(d["distortion_coefficients"]["data"], dtype=np.float64).reshape(-1)
    wh = (int(d["image_width"]), int(d["image_height"]))
    return K, D, wh


def load_armor_sizes(config_dir):
    """读 armor_params.yaml → {"small": (w, h), "large": (w, h)}，单位 m。"""
    d = load_yaml(os.path.join(config_dir, "armor_params.yaml"))
    out = {}
    for key in ("small_armor", "large_armor"):
        c = d[key]
        short = "small" if key == "small_armor" else "large"
        out[short] = (float(c["width"]), float(c["height"]))
    return out


# ---------------------------------------------------------------------------
# 坑 1：内参分辨率换算
# ---------------------------------------------------------------------------
def adapt_intrinsics(K, D, calib_wh, video_wh, mode="scale"):
    """把标定分辨率下的 K/D 换算到视频分辨率。

    mode:
      scale —— 视频是标定图的缩放版：fx, cx 乘 W比；fy, cy 乘 H比。
                （本项目 1440x1080 → 1624x1240，默认用这个）
      crop  —— 标定图是视频的中心裁剪：焦距不变，主点加裁剪偏移。
      raw   —— 不换算（仅当内参已按视频分辨率标定时使用）。

    为什么必须换算：检测角点是视频像素坐标（1624x1240），拿 1440x1080 的 K
    去投影会整体错位，重投影误差几百像素，PnP 出来的距离也不对。
    """
    import numpy as np
    K2 = K.copy()
    sw, sh = calib_wh
    dw, dh = video_wh
    if mode == "scale":
        sx, sy = dw / float(sw), dh / float(sh)
        K2[0, 0] *= sx
        K2[0, 2] *= sx
        K2[1, 1] *= sy
        K2[1, 2] *= sy
    elif mode == "crop":
        K2[0, 2] += (dw - sw) / 2.0
        K2[1, 2] += (dh - sh) / 2.0
    elif mode == "raw":
        pass
    else:
        raise ValueError("未知 intrinsics mode: %s" % mode)
    return K2, np.array(D, dtype=np.float64).copy()


# ---------------------------------------------------------------------------
# 坑 2：物点顺序
# ---------------------------------------------------------------------------
def object_points(w, h, order="tl_bl_br_tr"):
    """装甲板平面 z=0、中心原点的 4 个物点，按指定顺序返回 (4,3)。

    约定：x 向右（灯条连线方向），y 向上，z 为板面法向。

    order:
      tl_bl_br_tr —— 与检测角点同序：左上、左下、右下、右上。【默认，正确】
      literal     —— yaml 里的枚举顺序 (+,+)(-,+)(-,-)(+,-)，即右上、左上、
                     左下、右下。保留此选项是为了课堂演示"照抄会怎样"。

    为什么不能照抄 yaml：yaml 只是列出 4 个点，没有按角点顺序排。
    YOLO 输出列 0..7 的顺序是 左上→左下→右下→右上，物点必须同序，
    否则 PnP 会把左上看成右上，解出的姿态绕光轴错 180°（距离可能仍近似对，
    但法向反了，阶段 5 做坐标转换时会错）。
    """
    import numpy as np
    corners = {
        "tl": (-w / 2.0, +h / 2.0, 0.0),  # 左上
        "bl": (-w / 2.0, -h / 2.0, 0.0),  # 左下
        "br": (+w / 2.0, -h / 2.0, 0.0),  # 右下
        "tr": (+w / 2.0, +h / 2.0, 0.0),  # 右上
    }
    if order == "tl_bl_br_tr":
        keys = ["tl", "bl", "br", "tr"]
    elif order == "literal":
        keys = ["tr", "tl", "bl", "br"]
    else:
        raise ValueError("未知物点顺序: %s" % order)
    return np.array([corners[k] for k in keys], dtype=np.float64)


# ---------------------------------------------------------------------------
# PnP 求解 + 重投影
# ---------------------------------------------------------------------------
def solve_pnp(obj_pts, img_pts, K, D, method="full"):
    """解 PnP，返回 (ok, rvec 3x1, tvec 3x1)。

    method:
      full      —— 直接把畸变系数 D 交给 solvePnP 迭代求解（推荐，题面建议之一）
      undistort —— 先 undistortPoints 去畸变再用零畸变求解（题面建议的另一条路）
    """
    import cv2
    import numpy as np
    img = np.asarray(img_pts, dtype=np.float64).reshape(-1, 1, 2)
    if method == "undistort":
        und = cv2.undistortPoints(img, K, D, P=K)
        ok, rvec, tvec = cv2.solvePnP(obj_pts, und, K, None,
                                     flags=cv2.SOLVEPNP_ITERATIVE)
    elif method == "full":
        ok, rvec, tvec = cv2.solvePnP(obj_pts, img, K, D,
                                     flags=cv2.SOLVEPNP_ITERATIVE)
    else:
        raise ValueError("未知 PnP 方法: %s" % method)
    return ok, rvec, tvec


def reproject(obj_pts, rvec, tvec, K, D):
    """把 3D 物点投回图像像素坐标，返回 (4,2)。"""
    import cv2
    proj, _ = cv2.projectPoints(obj_pts, rvec, tvec, K, D)
    return proj.reshape(-1, 2)


def reproj_errors(detected, projected):
    """逐点欧氏误差（像素），返回 (mean, max, per_point)。"""
    import numpy as np
    e = np.linalg.norm(np.asarray(detected, dtype=np.float64) -
                       np.asarray(projected, dtype=np.float64), axis=1)
    return float(e.mean()), float(e.max()), e


def class_to_size(cls, sizes, forced=None):
    """类别 → 装甲板尺寸。默认 1~5 小装甲、6~8（前哨/哨兵/基地）大装甲。

    这只是教学默认映射；真实机器人 1 号（英雄）可能是大装甲，
    按题目要求改这里即可，或用 --armor-type small|large 全局覆盖。
    """
    if forced:
        return sizes[forced]
    return sizes["large"] if int(cls) >= 6 else sizes["small"]


# ---------------------------------------------------------------------------
# 角点来源 A：直接跑检测（复用 detector_py，保证与阶段 2 完全同链路）
# ---------------------------------------------------------------------------
def _load_detect_fn():
    """按优先级找阶段 2 的 detect()：单体 detector_py → 模块化版。

    两种布局都能用：
      - model/ 下有 detector_py.py（早期容器/Windows 源）
      - model/ 下只有 Processing_and_converting_image_information/（模块化版）
    """
    try:
        import detector_py
        return detector_py.detect, "detector_py.py"
    except ImportError:
        pass
    mod_dir = os.path.join(HERE, "Processing_and_converting_image_information")
    if os.path.isdir(mod_dir):
        sys.path.insert(0, HERE)
        sys.path.insert(0, mod_dir)
        # 模块化版的 detect 签名是 (net, bgr, conf_th, sat_min, color_resp_min)
        import main as mod_main
        def detect_adapter(net, bgr, conf_th=0.5, sat_min=60.0):
            out = mod_main.detect(net, bgr, conf_th=conf_th, sat_min=sat_min)
            # Armor 对象 → 与单体版一致的四元组
            return [(a.pts, a.conf, a.cls, a.color) for a in out]
        return detect_adapter, "Processing_and_converting_image_information/main.py"
    raise RuntimeError("找不到阶段 2 检测实现（detector_py.py 或模块化目录）")


def detect_frame(net, frame, conf_th=0.5, sat_min=60.0, detect_fn=None):
    """返回 [(pts4x2, conf, cls, color), ...]，pts 已是视频原图坐标。"""
    if detect_fn is None:
        detect_fn, _ = _load_detect_fn()
    return detect_fn(net, frame, conf_th=conf_th, sat_min=sat_min)


def run_on_video(model, video, frames, conf_th, sat_min, outdir,
                 config_dir, lens, intr_mode, pnp_method, obj_order,
                 armor_type, err_limit):
    import cv2
    import numpy as np

    sys.path.insert(0, HERE)
    detect_fn, detect_src = _load_detect_fn()
    print("[信息] 检测实现:", detect_src)
    net = cv2.dnn.readNetFromONNX(model)
    if net.empty():
        raise RuntimeError("ONNX 加载失败: %s" % model)
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise RuntimeError("视频打不开: %s" % video)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print("[信息] 视频分辨率 %dx%d，共 %d 帧" % (w, h, total))

    K, D, calib_wh = load_intrinsics(config_dir, lens)
    K, D = adapt_intrinsics(K, D, calib_wh, (w, h), intr_mode)
    sizes = load_armor_sizes(config_dir)
    print("[信息] 标定分辨率 %dx%d → 有效 K fx=%.1f fy=%.1f cx=%.1f cy=%.1f" %
          (calib_wh[0], calib_wh[1], K[0, 0], K[1, 1], K[0, 2], K[1, 2]))

    if outdir:
        os.makedirs(outdir, exist_ok=True)

    rows = []
    for idx in frames:
        if idx < 0 or idx >= total:
            print("[跳过] 帧号 %d 超出范围" % idx)
            continue
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            print("[跳过] 帧 %d 读取失败" % idx)
            continue
        armors = detect_frame(net, frame, conf_th, sat_min, detect_fn)
        vis = frame.copy()
        per_frame = []
        for a_idx, (pts, conf, cls, color) in enumerate(armors):
            sz = class_to_size(cls, sizes, armor_type)
            obj = object_points(sz[0], sz[1], obj_order)
            okp, rvec, tvec = solve_pnp(obj, pts, K, D, pnp_method)
            if not okp:
                print("  [警告] 帧 %d 目标 %d PnP 失败" % (idx, a_idx))
                continue
            proj = reproject(obj, rvec, tvec, K, D)
            mean_e, max_e, _ = reproj_errors(pts, proj)
            dist = float(np.linalg.norm(tvec))
            row = dict(frame=idx, armor=a_idx, cls=cls, color=color,
                       size=("small" if sz == sizes["small"] else "large"),
                       w=sz[0], h=sz[1],
                       tx=float(tvec[0, 0]), ty=float(tvec[1, 0]), tz=float(tvec[2, 0]),
                       dist=dist, rx=float(rvec[0, 0]), ry=float(rvec[1, 0]),
                       rz=float(rvec[2, 0]), err_mean=mean_e, err_max=max_e)
            rows.append(row)
            per_frame.append((row, pts, proj))
            mark = "OK" if max_e <= err_limit else "BAD"
            print("  帧 %4d 目标 %d: %s/%s dist=%6.2fm  err mean=%.2f max=%.2f px  [%s]" %
                  (idx, a_idx, cls, "R" if color == 1 else "B", dist, mean_e, max_e, mark))
        # 叠图：绿=检测角点，红=重投影角点
        if outdir:
            for row, pts, proj in per_frame:
                p = np.asarray(pts, dtype=np.int32).reshape(-1, 1, 2)
                q = np.asarray(proj, dtype=np.int32).reshape(-1, 1, 2)
                cv2.polylines(vis, [p], True, (0, 255, 0), 2)   # BGR 绿
                cv2.polylines(vis, [q], True, (0, 0, 255), 2)   # BGR 红
                cv2.putText(vis, "d=%.1fm e=%.1fpx" % (row["dist"], row["err_mean"]),
                            tuple(p[0, 0]), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                            (255, 255, 0), 2)
            cv2.imwrite(os.path.join(outdir, "frame_%04d.jpg" % idx), vis)
    cap.release()
    return rows


# ---------------------------------------------------------------------------
# 角点来源 B：离线 CSV
#   列名：frame,cls,color,x0,y0,x1,y1,x2,y2,x3,y3
#   （角点顺序：左上、左下、右下、右上，即 col 0..7）
# ---------------------------------------------------------------------------
def run_on_csv(csv_path, video_wh, config_dir, lens, intr_mode, pnp_method,
               obj_order, armor_type, err_limit):
    import numpy as np

    K, D, calib_wh = load_intrinsics(config_dir, lens)
    K, D = adapt_intrinsics(K, D, calib_wh, video_wh, intr_mode)
    sizes = load_armor_sizes(config_dir)
    print("[信息] 有效 K fx=%.1f fy=%.1f cx=%.1f cy=%.1f" %
          (K[0, 0], K[1, 1], K[0, 2], K[1, 2]))

    rows = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            pts = np.array([[float(r["x%d" % k]), float(r["y%d" % k])]
                            for k in range(4)], dtype=np.float64)
            cls = int(r["cls"])
            color = int(r.get("color", 0))
            sz = class_to_size(cls, sizes, armor_type)
            obj = object_points(sz[0], sz[1], obj_order)
            ok, rvec, tvec = solve_pnp(obj, pts, K, D, pnp_method)
            if not ok:
                continue
            proj = reproject(obj, rvec, tvec, K, D)
            mean_e, max_e, _ = reproj_errors(pts, proj)
            dist = float(np.linalg.norm(tvec))
            rows.append(dict(frame=int(r["frame"]), armor=0, cls=cls, color=color,
                             size=("small" if sz == sizes["small"] else "large"),
                             w=sz[0], h=sz[1],
                             tx=float(tvec[0, 0]), ty=float(tvec[1, 0]),
                             tz=float(tvec[2, 0]), dist=dist,
                             rx=float(rvec[0, 0]), ry=float(rvec[1, 0]),
                             rz=float(rvec[2, 0]),
                             err_mean=mean_e, err_max=max_e))
            print("  帧 %4d: dist=%6.2fm err mean=%.2f max=%.2f px [%s]" %
                  (int(r["frame"]), dist, mean_e, max_e,
                   "OK" if max_e <= err_limit else "BAD"))
    return rows


# ---------------------------------------------------------------------------
# 结果导出 + 验收打印
# ---------------------------------------------------------------------------
def write_results(rows, out_csv):
    fields = ["frame", "armor", "cls", "color", "size", "w", "h",
              "tx", "ty", "tz", "dist", "rx", "ry", "rz", "err_mean", "err_max"]
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("[输出] %s（%d 条）" % (out_csv, len(rows)))


def acceptance(rows, err_limit):
    import numpy as np
    if not rows:
        print("[验收] 无结果，跳过")
        return
    em = np.array([r["err_mean"] for r in rows])
    ex = np.array([r["err_max"] for r in rows])
    ds = np.array([r["dist"] for r in rows])
    ok = int((ex <= err_limit).sum())
    print("\n===== 阶段 4 验收 =====")
    print("重投影误差 mean: 平均 %.2f px，最大 %.2f px" % (em.mean(), ex.max()))
    print("距离 dist: 最小 %.2f m，中位 %.2f m，最大 %.2f m" %
          (ds.min(), np.median(ds), ds.max()))
    print("err_max <= %.1f px 的目标: %d/%d" % (err_limit, ok, len(rows)))
    if ok == len(rows) and ds.min() > 0.1 and ds.max() < 50:
        print("结论：PASS —— 重投影贴合、位姿平移为合理米级")
    else:
        print("结论：需检查 —— 若误差大，优先核对内参换算 mode 与物点顺序")


# ---------------------------------------------------------------------------
# 自检：用已知位姿合成角点，验证 solvePnP + 重投影链路本身正确
# ---------------------------------------------------------------------------
def selftest(config_dir, lens, intr_mode, obj_order, pnp_method):
    import cv2
    import numpy as np
    K, D, calib_wh = load_intrinsics(config_dir, lens)
    K, D = adapt_intrinsics(K, D, calib_wh, (1624, 1240), intr_mode)
    obj = object_points(0.225, 0.055, obj_order)
    # 造一个已知位姿：绕 x 轴 -10°、绕 y 轴 +8°，相机前方 5 米
    Rx = np.array([[1, 0, 0], [0, math.cos(-0.17), -math.sin(-0.17)],
                   [0, math.sin(-0.17), math.cos(-0.17)]])
    Ry = np.array([[math.cos(0.14), 0, math.sin(0.14)], [0, 1, 0],
                   [-math.sin(0.14), 0, math.cos(0.14)]])
    rvec_true = cv2.Rodrigues(Ry.dot(Rx))[0]
    tvec_true = np.array([[0.3], [-0.2], [5.0]])
    proj, _ = cv2.projectPoints(obj, rvec_true, tvec_true, K, D)
    img = proj.reshape(-1, 2)

    ok, rvec, tvec = solve_pnp(obj, img, K, D, pnp_method)
    back = reproject(obj, rvec, tvec, K, D)
    mean_e, max_e, _ = reproj_errors(img, back)
    dist_err = abs(float(np.linalg.norm(tvec)) - float(np.linalg.norm(tvec_true)))
    print("===== 自检（合成已知位姿，无噪声）=====")
    print("PnP 成功:", ok)
    print("真值距离 %.6f m，解出 %.6f m，差 %.2e m" %
          (np.linalg.norm(tvec_true), np.linalg.norm(tvec), dist_err))
    print("重投影误差 mean=%.3e px  max=%.3e px" % (mean_e, max_e))
    # 浮点迭代解的残差在 1e-5 px / 1e-6 m 量级属正常；阈值放宽到远小于 1 px 即可
    if ok and mean_e < 1e-3 and dist_err < 1e-4:
        print("结论：PASS —— PnP 解算链路正确")
    else:
        print("结论：FAIL —— 检查 obj_order / intrinsics mode")


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(
        description="阶段 4：PnP 解算 + 重投影验证",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""角点 CSV 格式（表头必须有）：
frame,cls,color,x0,y0,x1,y1,x2,y2,x3,y3
0,3,1,350,600,352,760,470,758,468,598
角点顺序：左上、左下、右下、右上（对应 YOLO 输出 col 0..7）。""")
    ap.add_argument("model", nargs="?", help="0526.onnx（输入 A 时必填）")
    ap.add_argument("video", nargs="?", help="original_video.mp4（输入 A 时必填）")
    ap.add_argument("--corners", help="输入 B：离线角点 CSV")
    ap.add_argument("--frames", default="0,60,120,180,240,300",
                    help="要处理的帧号，逗号分隔（默认 0,60,...,300）")
    ap.add_argument("--config-dir", help="config 目录（默认自动探测）")
    ap.add_argument("--lens", default="6mm", choices=["6mm", "8mm"],
                    help="镜头（默认 6mm，题面指定）")
    ap.add_argument("--intrinsics-mode", default="scale",
                    choices=["scale", "crop", "raw"],
                    help="内参分辨率换算方式（默认 scale，见 README）")
    ap.add_argument("--pnp-method", default="full", choices=["full", "undistort"],
                    help="full=带畸变直接解；undistort=先去畸变（默认 full）")
    ap.add_argument("--obj-order", default="tl_bl_br_tr",
                    choices=["tl_bl_br_tr", "literal"],
                    help="物点顺序（默认与角点同序；literal 仅供课堂对比）")
    ap.add_argument("--armor-type", choices=["small", "large"],
                    help="强制所有目标用同一尺寸（默认按类别映射）")
    ap.add_argument("--conf", type=float, default=0.5, help="检测置信度阈值")
    ap.add_argument("--sat-min", type=float, default=60.0, help="框内饱和度下限")
    ap.add_argument("--out", default="pnp_results.csv", help="结果 CSV")
    ap.add_argument("--outdir", default="pnp_shots", help="叠图输出目录（空串=不存图）")
    ap.add_argument("--err-limit", type=float, default=5.0,
                    help="重投影误差合格上限，像素（默认 5）")
    ap.add_argument("--video-wh", default="1624x1240",
                    help="离线 CSV 模式下的图像分辨率")
    ap.add_argument("--selftest", action="store_true", help="合成位姿自检，不需模型/视频")
    args = ap.parse_args()

    config_dir = os.path.abspath(args.config_dir) if args.config_dir else find_config_dir()

    if args.selftest:
        selftest(config_dir, args.lens, args.intrinsics_mode, args.obj_order, args.pnp_method)
        return

    if args.corners:
        w, h = (int(x) for x in args.video_wh.lower().split("x"))
        rows = run_on_csv(args.corners, (w, h), config_dir, args.lens,
                          args.intrinsics_mode, args.pnp_method, args.obj_order,
                          args.armor_type, args.err_limit)
    elif args.model and args.video:
        frames = [int(x) for x in args.frames.split(",") if x.strip()]
        rows = run_on_video(args.model, args.video, frames, args.conf, args.sat_min,
                            args.outdir, config_dir, args.lens, args.intrinsics_mode,
                            args.pnp_method, args.obj_order, args.armor_type,
                            args.err_limit)
    else:
        ap.print_help()
        print("\n[提示] 需要 --selftest，或 --corners CSV，或 模型 视频 两个位置参数")
        return

    write_results(rows, args.out)
    acceptance(rows, args.err_limit)


if __name__ == "__main__":
    main()
