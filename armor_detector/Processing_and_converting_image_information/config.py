
from phase_log import get_logger, STAGE_DETECT  # noqa: E402
log = get_logger(STAGE_DETECT, "config")

# -*- coding: utf-8 -*-
"""全局参数。把阈值集中放一处，避免散落在各功能文件里。"""

INPUT_SIZE = 640       # 网络固定输入边长（正方形）
CONF_TH = 0.5          # 置信度阈值：低于此值的目标丢弃
IOU_TH = 0.5           # NMS 的 IoU 阈值：重叠超过此值的框合并
SAT_MIN = 60.0         # 框内饱和度下限：挡地板反光（装甲板 93~117，地板 36）
COLOR_RESP_MIN = 3.0   # 颜色响应下限：挡椅子误判（真目标 +6，椅子 +0.45）

# 类别表：模型输出是 1-based（index 0=背景/未使用，index 3=数字"3"）。
# 首位放占位符，让 class_name(idx) 直接用模型输出的 idx 查表。
CLASSES = ["bg", "1", "2", "3", "4", "5", "outpost", "sentry", "base"]


def class_name(idx):
    """把类别 index 翻译成可读名字。"""
    return CLASSES[idx] if 0 <= idx < len(CLASSES) else str(idx)


def show_help():
    log.info(__doc__)
    log.important("用法: python3 main.py <模型.onnx> <视频> [置信度阈值] [每隔N帧存图] [输出目录] [饱和度下限]")
    log.important("例:   python3 main.py 0526.onnx ../data/original_video.mp4 0.5 60 shots")
