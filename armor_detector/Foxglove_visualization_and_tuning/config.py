# -*- coding: utf-8 -*-
"""
【全局配置】阶段 6 的默认参数、路径探测、YAML/CSV 读取、命令行解析。

做什么：
  集中放可视化与调参的默认参数（话题名、帧率、颜色、阈值上下限、内存帧数等），
  提供 config 目录/数据文件自动探测（Windows 源布局 / WSL 容器布局都能用），
  以及 CLI 解析，让 main.py 只做流程串联。

为什么：
  阶段 3/4/5 踩过"路径写死""模块同名 config 冲突"的坑。这里沿用约定：
  本模块目录名是 Foxglove_visualization_and_tuning/，与主程序同目录的 config.py
  只在本模块内被绝对导入，不污染阶段 2/3 的 config。

输入输出：
  导出常量、find_*() 路径探测、read_yaml/read_csv、build_parser()。
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ARMOR_DIR = os.path.dirname(HERE)

# ---- ROS2 话题名（Foxglove 侧按这些名字加面板）----
TOPIC_IMAGE_RAW = "/camera/image_raw"          # sensor_msgs/Image 原始图像
TOPIC_IMAGE_OVERLAY = "/vision/image_overlay"  # sensor_msgs/Image 画了角点/重投影
TOPIC_CORNERS = "/vision/corners"              # visualization_msgs/Marker 检测角点(绿)
TOPIC_REPROJ = "/vision/reprojection"          # visualization_msgs/Marker 重投影点(红)
TOPIC_ERRORS = "/vision/errors"                # visualization_msgs/Marker 误差连线
TOPIC_TARGETS = "/vision/targets"              # visualization_msgs/MarkerArray 目标3D位姿

# ---- 可视化默认参数 ----
DEFAULT_FRAME = "0,60,120,180,240,300"  # 离线抽帧（离线生成 scene 用）
DEFAULT_FPS = 10.0                       # 节点发布帧率
DEFAULT_QUEUE = 10                       # QoS 队列深度
DEFAULT_USE_URDF = True                  # 是否随 launch 启 robot_state_publisher
DEFAULT_SMOOTH_ALPHA = 0.5               # EMA 平滑系数（0=不动，1=不平滑）
DEFAULT_CONF = 0.5                       # 检测置信度阈值
DEFAULT_IOU = 0.5                        # NMS IoU 阈值
DEFAULT_SAT_MIN = 60.0                   # 框内饱和度下限
DEFAULT_PNP_METHOD = "full"              # full / undistort

# 参数可调范围（tuning/params.py 用，也是 ros2 param 的硬性校验）
PARAM_LIMITS = {
    "conf_th": (0.0, 1.0),
    "iou_th": (0.0, 1.0),
    "sat_min": (0.0, 255.0),
    "color_resp_min": (0.0, 100.0),
    "smooth_alpha": (0.0, 1.0),
    "publish_rate": (1.0, 60.0),
}

# Marker 颜色（RGB 0~1，Foxglove/RViz 约定）
COLOR_GREEN = (0.0, 1.0, 0.2)   # 检测角点
COLOR_RED = (1.0, 0.1, 0.1)     # 重投影点
COLOR_BLUE = (0.2, 0.5, 1.0)    # 目标位姿
COLOR_YELLOW = (1.0, 0.9, 0.0)  # 误差标注


def find_config_dir():
    """找含 camera_intrinsics_6mm.yaml 的 config 目录（Windows 源 / WSL 容器两布局）。"""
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


def resolve_input(path, script_dir=None):
    """
    做什么：相对路径先按 cwd 找，找不到再回退到脚本目录。
    为什么：阶段 4/5 教训——用户常在上级目录敲裸文件名，必须做回退。
    """
    if not path:
        return path
    if os.path.isabs(path) or os.path.exists(path):
        return path
    base = script_dir or HERE
    alt = os.path.join(base, os.path.basename(path))
    if os.path.exists(alt):
        return alt
    return path  # 保持原样，让 open() 抛出带明确路径的异常


def read_yaml(path):
    """读 YAML（延迟 import，裸环境 --help 也能用）。"""
    import yaml
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_csv(path):
    """读 CSV → list[dict]。"""
    import csv
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_parser():
    """定义命令行参数。"""
    import argparse
    ap = argparse.ArgumentParser(
        description="阶段 6：Foxglove 可视化与实时调参",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""运行示例（在 armor_detector/ 或容器 model/ 下）：
  python3 Foxglove_visualization_and_tuning/main.py --selftest
  python3 Foxglove_visualization_and_tuning/main.py --video ../official_data/data/original_video.mp4
  # ROS2 容器里：
  #   bash Foxglove_visualization_and_tuning/ros2_node/start_foxglove.sh
  #   ros2 param set /exam_vision conf_th 0.7""")
    ap.add_argument("--video", help="原视频（离线叠加图取帧用）")
    ap.add_argument("--pnp-csv", default="pnp_results.csv", help="阶段4结果 CSV")
    ap.add_argument("--target-csv", default="target_base.csv", help="阶段5目标 base 系 CSV")
    ap.add_argument("--corners-csv", default="corners_example.csv", help="检测角点 CSV")
    ap.add_argument("--frames", default=DEFAULT_FRAME, help="离线抽帧号，逗号分隔")
    ap.add_argument("--config-dir", help="config 目录（默认自动探测）")
    ap.add_argument("--outdir", default="vision_scene", help="离线可视化产出目录")
    ap.add_argument("--json-out", default="vision_scene.json", help="场景 JSON 输出")
    ap.add_argument("--fps", type=float, default=DEFAULT_FPS, help="节点发布帧率")
    ap.add_argument("--selftest", action="store_true", help="自检，不需视频/ROS2")
    return ap
