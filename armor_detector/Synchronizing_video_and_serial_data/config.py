# -*- coding: utf-8 -*-
"""
阶段3 模块：config —— 集中配置（路径 / 容差 / 采样帧 / 导出列）

做什么：
  保存所有"会变的量"：数据目录、默认打印哪些帧、验收容差、导出 CSV 的列名。
为什么：
  路径和阈值散落在各个模块里，换数据集或改验收标准时容易漏改一处。
  集中到 config.py 后，改一个地方全链路生效，也方便讲课时指出"可调参数在哪"。
输入：无。
输出：其他模块 import 的常量。

注意：本目录位于 armor_detector/ 下，official_data/data 要回退两级（../..）。
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def resolve_data_dir(base=None):
    """自动探测数据目录，兼容两种布局：

    Windows 工作区：armor_detector/Synchronizing.../  → ../../official_data/data
    容器（用户实测）：official_data/model/Synchronizing.../ → ../../data
    再兜底 ../data（模块直接放在 official_data/ 下时）。

    探测依据是 timestamps.csv + serial_receive.csv 同时存在；
    都找不到时返回第一个候选，让报错信息指向最常见的位置。
    """
    base = base or BASE_DIR
    candidates = [
        os.path.normpath(os.path.join(base, "..", "..", "official_data", "data")),
        os.path.normpath(os.path.join(base, "..", "..", "data")),
        os.path.normpath(os.path.join(base, "..", "data")),
    ]
    for c in candidates:
        if (os.path.isfile(os.path.join(c, "timestamps.csv")) and
                os.path.isfile(os.path.join(c, "serial_receive.csv"))):
            return c
    return candidates[0]


# timestamps.csv 与 serial_receive.csv 所在目录（可用 --data-dir 覆盖）
DEFAULT_DATA_DIR = resolve_data_dir()

# 默认抽样打印的帧号（验收时肉眼核对用）
DEFAULT_SAMPLES = "0,1,100,240,1000,3000,6179"

# 验收容差：实测有 113.8ms 串口空档，最大最近邻误差 55.4ms，故默认放宽到 60ms
CHECK_TOLERANCE_MS = 60.0

# 超过 5ms 就单独告警（正常帧 p95 只有 1.768ms），用于暴露数据空档帧
WARN_TOLERANCE_MS = 5.0

# frame_pose.csv 的列顺序（阶段4 PnP 直接按列名读取）
OUTPUT_COLUMNS = [
    "frame", "video_ts_ns", "serial_ts_ns", "dt_ns",
    "roll_deg", "pitch_deg", "yaw_deg",
    "roll_rad", "pitch_rad", "yaw_rad", "bullet_speed",
]
