# -*- coding: utf-8 -*-
"""
【环境准备 ③】必要时装 openvino2onnx==1.0.4（已安装则自动跳过）。

做什么：
  pip install --break-system-packages openvino2onnx==1.0.4

为什么是 1.0.4 而不是最新的 1.1.0：
  1.1.0 依赖 numpy<2.2.0，而原容器 Python 3.14 只有 numpy 2.3+ 的 wheel，
  pip 退而编译源码、缺依赖直接失败。1.0.4 支持 Python 3.10+，实测可用。

  当前 WSL 是 Python 3.10，只要命令行已有 openvino2onnx 就不再重复安装。

输出：
  is_installed() -> bool；命令列表供 --print 展示。
"""

import importlib.util
import shutil
from config import CONVERTER_VERSION


def is_installed():
    try:
        if shutil.which("openvino2onnx") is not None:
            return True
        return importlib.util.find_spec("openvino2onnx") is not None
    except Exception:
        return False


def commands():
    return ["pip install --break-system-packages openvino2onnx==%s" % CONVERTER_VERSION]
