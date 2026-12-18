
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "config")

# -*- coding: utf-8 -*-
"""
【全局配置】阶段 5 的默认参数、路径探测、YAML/CSV 读取、命令行解析。

做什么：
  集中放默认文件名（外参/目标/同步数据）、config 目录探测、read_yaml/read_csv、
  以及命令行参数。config 目录探测兼容 Windows 源布局与 WSL model/ 布局。

为什么：
  参数与路径集中一处，学生调参只改这里；两种目录布局自动探测，避免写死路径
  导致换环境就 FileNotFoundError（阶段 3/4 都踩过这个坑）。

输入输出：
  导出 HERE / ARMOR_DIR、DEFAULT_* 常量、find_config_dir()、read_yaml()、
  read_csv()、resolve_input()、build_parser()
"""

import os
import csv

HERE = os.path.dirname(os.path.abspath(__file__))
ARMOR_DIR = os.path.dirname(HERE)

# ---- 默认文件 / 参数 ----
DEFAULT_EXTRINSICS = "camera_extrinsics.yaml"   # config/ 下
DEFAULT_PNP_CSV = "pnp_results.csv"             # 阶段 4 的相机系结果
DEFAULT_POSE_CSV = "frame_pose.csv"             # 阶段 3 的云台姿态（可选）
DEFAULT_OUT_CSV = "target_base.csv"             # 目标 base 系结果
DEFAULT_TF_JSON = "tf_static.json"              # ROS2 static TF 消息
DEFAULT_TARGET_TF_JSON = "target_tf.json"       # 目标位姿 TF 消息
DEFAULT_USE_GIMBAL = False                      # 默认固定 TF（题面/URDF 约定）


def find_config_dir():
    """找到含 camera_extrinsics.yaml 的 config 目录（Windows/WSL 两布局）。"""
    candidates = [
        os.path.join(ARMOR_DIR, "..", "official_data", "config"),  # Windows 源
        os.path.join(ARMOR_DIR, "..", "config"),                    # WSL model/ 旁
        os.path.join(HERE, "config"),
        os.path.join(os.getcwd(), "config"),
    ]
    for c in candidates:
        if os.path.isfile(os.path.join(c, "camera_extrinsics.yaml")):
            return os.path.abspath(c)
    raise FileNotFoundError("找不到 camera_extrinsics.yaml，请用 --config-dir 指定")


def resolve_input(path):
    """
    做什么：相对路径当前目录找不到时，回退到脚本目录/上级 armor_detector/ 找。
    为什么：延续阶段 4 的教训——用户常在 model/ 根下敲裸文件名，做路径回退更省心。
    输入：路径字符串    输出：实际存在的路径（找不到抛 FileNotFoundError）
    """
    if os.path.isfile(path):
        return path
    for base in (HERE, ARMOR_DIR, os.path.join(ARMOR_DIR, "..", "official_data", "data")):
        alt = os.path.join(base, path)
        if os.path.isfile(alt):
            log.info("[信息] 当前目录未找到 %s，改用: %s" % (path, alt))
            return os.path.abspath(alt)
    raise FileNotFoundError("找不到输入文件: %s（已在当前目录/脚本目录/armor_detector/data 查找）" % path)


def read_yaml(path):
    """读 YAML（延迟 import，--help 裸环境也能用）。"""
    import yaml
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_csv(path):
    """读 CSV → list[dict]（utf-8-sig 去 BOM，延续阶段 3 教训）。"""
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_parser():
    """定义命令行参数（接口风格与 PnP_solving 一致）。"""
    import argparse
    ap = argparse.ArgumentParser(
        description="阶段 5：坐标系转换与 TF 发布（模块化版）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""典型用法（在 model/ 或 armor_detector/ 目录）：
  python3 Coordinate_transform_and_TF/main.py --selftest
  python3 Coordinate_transform_and_TF/main.py
  python3 Coordinate_transform_and_TF/main.py --pnp-csv pnp_results.csv --use-gimbal-pose

产出：
  tf_static.json   两段静态 TF（ROS2 tf2_msgs/TFMessage 格式）
  target_base.csv  目标位置/姿态转到 base_link
  target_tf.json   目标位姿 TF（供 Foxglove/节点发布）
  publish_tf.sh    ROS2 容器里可直接 source+执行的静态 TF 发布命令""")
    ap.add_argument("--config-dir", help="config 目录（默认自动探测）")
    ap.add_argument("--extrinsics", default=DEFAULT_EXTRINSICS, help="外参 YAML 文件名")
    ap.add_argument("--pnp-csv", default=DEFAULT_PNP_CSV, help="阶段 4 相机系结果 CSV")
    ap.add_argument("--pose-csv", default=DEFAULT_POSE_CSV, help="阶段 3 云台姿态 CSV（--use-gimbal-pose 时用）")
    ap.add_argument("--out-csv", default=DEFAULT_OUT_CSV, help="目标 base 系结果 CSV")
    ap.add_argument("--tf-json", default=DEFAULT_TF_JSON, help="静态 TF 消息 JSON")
    ap.add_argument("--target-tf-json", default=DEFAULT_TARGET_TF_JSON, help="目标位姿 TF JSON")
    ap.add_argument("--use-gimbal-pose", action="store_true",
                    help="把串口 roll/pitch/yaw 合成进 base→camera_link（默认固定 TF，见 README）")
    ap.add_argument("--selftest", action="store_true", help="自检：四元数/变换链/光轴方向")
    return ap
