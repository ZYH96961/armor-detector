
from phase_log import get_logger, STAGE_FOXGLOVE  # noqa: E402
log = get_logger(STAGE_FOXGLOVE, "main")

# -*- coding: utf-8 -*-
"""
【总控】阶段 6：Foxglove 可视化与实时调参（离线数据准备 + 总入口）。

做什么：
  main.py 只做流程编排：
    读阶段4/5结果 → 按帧组装 scene（含重投影红点）→ 出叠加图/JSON → 验收打印。
  真正的 ROS2 发布与实时调参在 ros2_node/ 下（容器里跑），本脚本负责让两端数据一致。

为什么：
  本地无 ROS2、容器有 ROS2。把"数据组装/导出"放本脚本（本地可跑），
  "发布/调参"放节点（容器可跑），用 vision_scene.json 作公共契约，
  两端产出可逐项核对，符合阶段4/5 的模块化风格。

运行：
  python3 Foxglove_visualization_and_tuning/main.py --selftest
  python3 Foxglove_visualization_and_tuning/main.py --video ../official_data/data/original_video.mp4
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ARMOR_DIR = os.path.dirname(HERE)
for _p in (HERE, ARMOR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from config import build_parser, find_config_dir  # noqa: E402
from scene import load as S          # noqa: E402
from scene import assemble as A     # noqa: E402
from markers import build as M       # noqa: E402
from output import export as E       # noqa: E402
import selftest as selftest_mod      # noqa: E402


def _intrinsics(config_dir, video_wh):
    """读内参并换算到视频分辨率（与阶段4 scale 模式一致）。"""
    import numpy as np
    d = find_config_dir() if config_dir is None else config_dir
    y = __import__("config").read_yaml(os.path.join(d, "camera_intrinsics_6mm.yaml"))
    K = np.array(y["camera_matrix"]["data"], dtype=np.float64).reshape(3, 3)
    D = np.array(y["distortion_coefficients"]["data"], dtype=np.float64).reshape(-1)
    sw, sh = int(y["image_width"]), int(y["image_height"])
    dw, dh = video_wh
    K[0, 0] *= dw / sw; K[0, 2] *= dw / sw
    K[1, 1] *= dh / sh; K[1, 2] *= dh / sh
    return K, D


def run_offline(args):
    """离线：组装所有帧 scene + 出图 + 验收。"""
    frames = [int(x) for x in args.frames.split(",") if x.strip()]
    pnp = S.load_pnp(args.pnp_csv)
    targets = S.load_targets(args.target_csv)
    corners = S.load_corners(args.corners_csv)
    images = S.grab_frames(args.video, frames) if args.video else {}

    # 视频分辨率：优先用图，其次回退默认（与阶段4 DEFAULT_VIDEO_WH 一致）
    if images:
        any_img = next(iter(images.values()))
        video_wh = (any_img.shape[1], any_img.shape[0])
    else:
        video_wh = (1624, 1240)
    K, D = _intrinsics(args.config_dir, video_wh)
    log.info("[信息] 视频分辨率 %dx%d，帧 %s" % (video_wh[0], video_wh[1], frames))

    scenes, markers = [], {}
    for f in frames:
        sc = A.assemble_frame(f, images.get(f), corners.get(f, []),
                              pnp.get(f, []), targets.get(f, []), K, D)
        scenes.append(sc)
        markers[str(f)] = M.all_markers(sc)
        log.info("  帧 %4d: %d 目标" % (f, len(sc["targets"])))

    E.export_scene(scenes, markers, images, args.outdir, args.json_out)
    ok = E.acceptance(scenes)
    log.important("结论：%s —— 离线可视化数据就绪，可在容器里启动节点发布" %
          ("PASS" if ok else "部分帧需检查"))
    return ok


def main():
    args = build_parser().parse_args()
    if args.selftest:
        return selftest_mod.run_all()
    return run_offline(args)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
