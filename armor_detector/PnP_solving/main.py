
from phase_log import get_logger, STAGE_PNP  # noqa: E402
log = get_logger(STAGE_PNP, "main")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
主程序（树状结构的根）——阶段 4：PnP 解算 + 重投影验证。

目录树（每个节点对应一个 .py 文件）：
    main.py                     根：流程总控 + CLI + 逐目标解算串联
    ├── config.py               全局参数 / 路径探测 / YAML / 命令行
    ├── calibration/            【标定参数】
    │   ├── intrinsics.py       ①读 K/D + 分辨率换算（坑 1）
    │   └── armor_size.py       ②读装甲尺寸 + 类别→尺寸映射
    ├── object_points/          【物点】
    │   └── build.py            ③构造 3D 物点（坑 2：顺序对应角点）
    ├── solve/                  【解算】
    │   └── pnp.py              ④solvePnP（full / undistort 两法）
    ├── reprojection/           【重投影】
    │   └── project.py          ⑤projectPoints + 逐点误差
    ├── corner_source/          【角点来源】
    │   ├── detect_adapter.py   ⑥找阶段 2 的 detect()（单体/模块化兼容）
    │   ├── from_video.py       ⑦视频逐帧检测拿角点
    │   └── from_csv.py         ⑧离线角点 CSV
    ├── output/                 【输出】
    │   ├── overlay.py          ⑨绿=检测 / 红=重投影 叠图
    │   ├── export.py           ⑩结果 CSV
    │   └── report.py           ⑪验收打印
    └── selftest.py             ⑫合成位姿自检（不需模型/视频）

运行（在 armor_detector/ 目录）：
    python3 PnP_solving/main.py --selftest
    python3 PnP_solving/main.py 0526.onnx ../data/original_video.mp4 --frames 0,60,120
    python3 PnP_solving/main.py --corners corners.csv
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # 绝对导入的根：所有子模块都从这里找

import numpy as np

from config import (find_config_dir, build_parser, DEFAULT_VIDEO_WH)
from calibration.intrinsics import load_intrinsics, adapt_intrinsics
from calibration.armor_size import load_armor_sizes, class_to_size
from object_points.build import object_points
from solve.pnp import solve_pnp
from reprojection.project import reproject, reproj_errors
from corner_source.detect_adapter import load_detect_fn
from corner_source.from_video import iter_detections
from corner_source.from_csv import iter_corners
from output.overlay import draw_overlays
from output.export import write_results
from output.report import acceptance
import selftest as selftest_mod


def solve_target(pts, cls, color, obj, K, D, pnp_method, frame, armor_idx,
                 sizes, sz, err_limit):
    """
    单个装目标的解算串联：solvePnP → 重投影 → 误差 → 结果 dict。
    视频流和离线 CSV 两条路共用这一段，保证解算逻辑只有一份。
    """
    ok, rvec, tvec = solve_pnp(obj, pts, K, D, pnp_method)
    if not ok:
        log.important("  [警告] 帧 %d 目标 %d PnP 失败" % (frame, armor_idx))
        return None
    proj = reproject(obj, rvec, tvec, K, D)
    mean_e, max_e, _ = reproj_errors(pts, proj)
    dist = float(np.linalg.norm(tvec))
    row = dict(frame=frame, armor=armor_idx, cls=cls, color=color,
               size=("small" if sz == sizes["small"] else "large"),
               w=sz[0], h=sz[1],
               tx=float(tvec[0, 0]), ty=float(tvec[1, 0]), tz=float(tvec[2, 0]),
               dist=dist, rx=float(rvec[0, 0]), ry=float(rvec[1, 0]),
               rz=float(rvec[2, 0]), err_mean=mean_e, err_max=max_e)
    mark = "OK" if max_e <= err_limit else "BAD"
    log.info("  帧 %4d 目标 %d: %s/%s dist=%6.2fm  err mean=%.2f max=%.2f px  [%s]" %
          (frame, armor_idx, cls, "R" if color == 1 else "B", dist, mean_e, max_e, mark))
    return row, pts, proj


def run_video_mode(args, config_dir):
    """输入 A：视频 → 检测角点 → 解算 → 叠图。"""
    detect_fn, detect_src = load_detect_fn()
    log.info("[信息] 检测实现: %s" % detect_src)

    # 先开一次视频拿分辨率/帧数（内参换算需要视频分辨率）
    import cv2
    probe = cv2.VideoCapture(args.video)
    if not probe.isOpened():
        raise RuntimeError("视频打不开: %s" % args.video)
    w = int(probe.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(probe.get(cv2.CAP_PROP_FRAME_HEIGHT))
    probe.release()

    K, D, calib_wh = load_intrinsics(config_dir, args.lens)
    K, D = adapt_intrinsics(K, D, calib_wh, (w, h), args.intrinsics_mode)
    sizes = load_armor_sizes(config_dir)
    log.info("[信息] 标定分辨率 %dx%d → 有效 K fx=%.1f fy=%.1f cx=%.1f cy=%.1f" %
          (calib_wh[0], calib_wh[1], K[0, 0], K[1, 1], K[0, 2], K[1, 2]))

    outdir = args.outdir
    if outdir:
        os.makedirs(outdir, exist_ok=True)

    frames = [int(x) for x in args.frames.split(",") if x.strip()]
    rows = []
    for idx, frame_bgr, armors in iter_detections(
            args.model, args.video, frames, args.conf, args.sat_min, detect_fn):
        items_for_overlay = []
        for a_idx, (pts, conf, cls, color) in enumerate(armors):
            sz = class_to_size(cls, sizes, args.armor_type)
            obj = object_points(sz[0], sz[1], args.obj_order)
            res = solve_target(pts, cls, color, obj, K, D, args.pnp_method,
                               idx, a_idx, sizes, sz, args.err_limit)
            if res:
                row, det_pts, proj = res
                rows.append(row)
                items_for_overlay.append((det_pts, proj, row["dist"], row["err_mean"]))
        if outdir:
            draw_overlays(frame_bgr, items_for_overlay,
                          os.path.join(outdir, "frame_%04d.jpg" % idx))
    return rows


def resolve_input(path):
    """
    做什么：把相对路径在当前工作目录找不到时，回退到脚本所在目录 PnP_solving/ 找。
    为什么：用户常在 model/ 下敲 `corners_example.csv`，但样例文件放在 PnP_solving/ 里，
            直接 open 会 FileNotFoundError。这一层让两种写法都能跑通。
    输入：路径字符串    输出：实际存在的路径
    """
    if os.path.isfile(path):
        return path
    alt = os.path.join(HERE, path)  # 回退到脚本目录
    if os.path.isfile(alt):
        log.info("[信息] 当前目录未找到 %s，改用脚本目录: %s" % (path, alt))
        return alt
    raise FileNotFoundError(
        "找不到角点 CSV: %s（也试过 %s）\n"
        "目录里自带 corners_example.csv，可直接用：\n"
        "  python3 PnP_solving/main.py --corners corners_example.csv --outdir \"\"" %
        (path, alt))


def run_csv_mode(args, config_dir):
    """输入 B：离线角点 CSV → 解算。"""
    corners_path = resolve_input(args.corners)
    w, h = (int(x) for x in args.video_wh.lower().split("x"))
    K, D, calib_wh = load_intrinsics(config_dir, args.lens)
    K, D = adapt_intrinsics(K, D, calib_wh, (w, h), args.intrinsics_mode)
    sizes = load_armor_sizes(config_dir)
    log.info("[信息] 有效 K fx=%.1f fy=%.1f cx=%.1f cy=%.1f" %
          (K[0, 0], K[1, 1], K[0, 2], K[1, 2]))

    rows = []
    for frame, cls, color, pts in iter_corners(corners_path):
        sz = class_to_size(cls, sizes, args.armor_type)
        obj = object_points(sz[0], sz[1], args.obj_order)
        res = solve_target(pts, cls, color, obj, K, D, args.pnp_method,
                           frame, 0, sizes, sz, args.err_limit)
        if res:
            rows.append(res[0])
    return rows


def main():
    ap = build_parser()
    args = ap.parse_args()
    config_dir = os.path.abspath(args.config_dir) if args.config_dir else find_config_dir()

    if args.selftest:
        selftest_mod.run(config_dir, args.lens, args.intrinsics_mode,
                         args.obj_order, args.pnp_method)
        return

    if args.corners:
        rows = run_csv_mode(args, config_dir)
    elif args.model and args.video:
        rows = run_video_mode(args, config_dir)
    else:
        ap.print_help()
        log.important("\n[提示] 需要 --selftest，或 --corners CSV，或 模型 视频 两个位置参数")
        return

    write_results(rows, args.out)
    acceptance(rows, args.err_limit)


if __name__ == "__main__":
    main()
