# -*- coding: utf-8 -*-
"""
【全局配置】阶段 4 的默认参数、路径探测、YAML 读取、命令行解析。

做什么：
  集中放所有可调默认值（阈值、帧号、输出路径、内参模式等），
  并提供 config 目录自动探测（Windows 源布局 / WSL 容器布局都能用）。
  命令行解析也放这里，让 main.py 只做流程串联。

为什么：
  参数散落在各功能文件里会导致改一个阈值要翻好几个文件。
  集中到 config.py 后，学生调参只需改这一处，或用命令行覆盖。

输入输出：
  无输入；导出 DEFAULT_* 常量、find_config_dir()、read_yaml()、build_parser()。
"""

import os

# 模块所在目录 armor_detector/PnP_solving/，上级 armor_detector/
HERE = os.path.dirname(os.path.abspath(__file__))
ARMOR_DIR = os.path.dirname(HERE)

# ---- 默认参数 ----
DEFAULT_FRAMES = "0,60,120,180,240,300"  # 抽帧（隔 60 帧）
DEFAULT_OUT = "pnp_results.csv"           # 结果 CSV
DEFAULT_OUTDIR = "pnp_shots"              # 叠图目录（空串=不存图）
DEFAULT_LENS = "6mm"                      # 题面指定 6mm 镜头
DEFAULT_INTR_MODE = "scale"               # 内参分辨率换算方式
DEFAULT_PNP_METHOD = "full"               # full=带畸变直接解
DEFAULT_OBJ_ORDER = "tl_bl_br_tr"         # 物点顺序（与角点同序）
DEFAULT_CONF = 0.5                        # 检测置信度阈值
DEFAULT_SAT_MIN = 60.0                    # 框内饱和度下限（挡地板反光）
DEFAULT_ERR_LIMIT = 5.0                   # 重投影误差合格上限（像素）
DEFAULT_VIDEO_WH = "1624x1240"            # 离线 CSV 模式的图像分辨率


def find_config_dir():
    """
    做什么：找到含 camera_intrinsics_6mm.yaml 的 config 目录。
    为什么：Windows 源里 armor_detector/ 与 official_data/ 是兄弟；
            WSL 里 PnP_solving/ 在 model/ 下，config/ 在 model/ 旁。两种布局都要支持。
    输入：无    输出：config 目录绝对路径（找不到抛 FileNotFoundError）
    """
    candidates = [
        os.path.join(ARMOR_DIR, "..", "official_data", "config"),  # Windows 源
        os.path.join(ARMOR_DIR, "..", "config"),                    # WSL model/ 旁
        os.path.join(HERE, "config"),
        os.path.join(os.getcwd(), "config"),
    ]
    for c in candidates:
        if os.path.isfile(os.path.join(c, "camera_intrinsics_6mm.yaml")):
            return os.path.abspath(c)
    raise FileNotFoundError("找不到 camera_intrinsics_6mm.yaml，请用 --config-dir 指定")


def read_yaml(path):
    """
    做什么：读 YAML 配置。
    为什么：延迟 import yaml，使 --help 在没装依赖的裸环境也能打印。
    输入：YAML 路径    输出：dict
    """
    import yaml
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_parser():
    """做什么：定义命令行参数。为什么：与单体版 pnp_solver.py 完全一致的接口。"""
    import argparse
    ap = argparse.ArgumentParser(
        description="阶段 4：PnP 解算 + 重投影验证（模块化版）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""角点 CSV 格式（表头必须有）：
frame,cls,color,x0,y0,x1,y1,x2,y2,x3,y3
0,3,1,350,600,352,760,470,758,468,598
角点顺序：左上、左下、右下、右上（对应 YOLO 输出 col 0..7）。""")
    ap.add_argument("model", nargs="?", help="0526.onnx（输入 A 时必填）")
    ap.add_argument("video", nargs="?", help="original_video.mp4（输入 A 时必填）")
    ap.add_argument("--corners", help="输入 B：离线角点 CSV")
    ap.add_argument("--frames", default=DEFAULT_FRAMES,
                    help="要处理的帧号，逗号分隔（默认 0,60,...,300）")
    ap.add_argument("--config-dir", help="config 目录（默认自动探测）")
    ap.add_argument("--lens", default=DEFAULT_LENS, choices=["6mm", "8mm"],
                    help="镜头（默认 6mm，题面指定）")
    ap.add_argument("--intrinsics-mode", default=DEFAULT_INTR_MODE,
                    choices=["scale", "crop", "raw"],
                    help="内参分辨率换算方式（默认 scale，见 README）")
    ap.add_argument("--pnp-method", default=DEFAULT_PNP_METHOD,
                    choices=["full", "undistort"],
                    help="full=带畸变直接解；undistort=先去畸变（默认 full）")
    ap.add_argument("--obj-order", default=DEFAULT_OBJ_ORDER,
                    choices=["tl_bl_br_tr", "literal"],
                    help="物点顺序（默认与角点同序；literal 仅供课堂对比）")
    ap.add_argument("--armor-type", choices=["small", "large"],
                    help="强制所有目标用同一尺寸（默认按类别映射）")
    ap.add_argument("--conf", type=float, default=DEFAULT_CONF, help="检测置信度阈值")
    ap.add_argument("--sat-min", type=float, default=DEFAULT_SAT_MIN, help="框内饱和度下限")
    ap.add_argument("--out", default=DEFAULT_OUT, help="结果 CSV")
    ap.add_argument("--outdir", default=DEFAULT_OUTDIR, help="叠图输出目录（空串=不存图）")
    ap.add_argument("--err-limit", type=float, default=DEFAULT_ERR_LIMIT,
                    help="重投影误差合格上限，像素（默认 5）")
    ap.add_argument("--video-wh", default=DEFAULT_VIDEO_WH,
                    help="离线 CSV 模式下的图像分辨率")
    ap.add_argument("--selftest", action="store_true", help="合成位姿自检，不需模型/视频")
    return ap
