
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "config")

# -*- coding: utf-8 -*-
"""全局参数：路径、版本、目标规格集中放一处，避免散落在各功能文件里。"""

# ── 文件名 ──
IR_XML = "0526.xml"          # OpenVINO IR 的结构文件（必须和 .bin 同目录）
IR_BIN = "0526.bin"          # OpenVINO IR 的权重文件（FP16）
ONNX_RAW = "0526.onnx"       # openvino2onnx 直接产出的模型（opset 19，7.6 MB）
ONNX_CLEAN = "0526_cv45.onnx"  # 清洗/降级后的模型（opset 13 / ir 7，OpenCV 4.5.4 可读）
ONNX_OP13 = "0526_op13.onnx"   # version_converter 试降级的产物（失败则不会生成）

# ── 目录 ──
MODEL_DIR = "/home/zyh/official_data/model"   # 容器里模型所在目录（运行时的 cwd）
DATA_SRC = "/home/zyh/official_data"          # 从 Windows 复制过来的目标目录
WIN_SHARE = "/mnt/c/Users/张宇航/Desktop/视觉,小工训/official_data"  # Windows 侧源目录

# ── 版本 / 目标 ──
CONVERTER_VERSION = "1.0.4"  # openvino2onnx 版本：1.1.0 要求 numpy<2.2，Python 3.14 装不上
TARGET_OPSET = 13            # OpenCV 4.5.4 的 dnn 最高只可靠支持到 opset 13
TARGET_IR_VERSION = 7        # 与 opset 13 配套的 ONNX ir_version

# ── 卷积模型规格（转换后核对用，来自「阶段 1：模型转换」规格表）──
EXPECT_INPUT_SHAPE = [1, 3, 640, 640]   # NCHW，RGB，0~1（推理时需 /255）
EXPECT_OUTPUT_LAST_DIM = 22             # 输出 [1, N, 22]，22 列含义见阶段 1 文档
MAPPING_PATCH = "from onnx._mapping import *\n"  # onnx ≥1.20 移除 mapping，需转发旧接口


def show_help():
    log.info(__doc__)
    log.important("用法:")
    log.info("  python3 main.py --print                只打印每一步该敲的命令，不执行（教学/核对用）")
    log.info("  python3 main.py all                    顺序执行 环境准备→转换→验证→兼容清洗")
    log.info("  python3 main.py setup|convert|verify|compat   只执行某一个阶段")
    log.info("  python3 main.py patch|inspect|spec|clean      执行单个节点")
    log.important("例:")
    log.info("  cd /home/zyh/official_data/model")
    log.info("  python3 IR_to_ONNX/main.py all")
