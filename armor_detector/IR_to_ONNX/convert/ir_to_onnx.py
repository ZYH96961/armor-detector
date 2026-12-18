# -*- coding: utf-8 -*-
"""
【转换】把 OpenVINO IR 转成 ONNX。

做什么：
  在 model/ 目录里执行 openvino2onnx 0526.xml 0526.onnx。
  0526.xml（结构）和 0526.bin（权重）必须放在同一目录，工具会自动配对。

为什么用 openvino2onnx 而不是 ov.convert_model / mo：
  阶段 1 文档给了三条路，容器里真跑通的是 openvino2onnx 1.0.4：
    - ov.convert_model("0526.xml") + ov.save_model(...) 需要完整 OpenVINO Python 环境；
    - mo --input_model 0526.xml 在新版 OpenVINO 里已被弃用；
    - openvino2onnx 是独立 CLI，依赖少，配好 mapping 补丁就能跑。

输出：
  0526.onnx，约 7.6 MB。原 bin 只有 3.8 MB——因为 half_to_float pass
  把 FP16 权重升成了 FP32（符合官方 README「建议转 FP32」），体积翻倍属正常。
"""

import subprocess
from config import IR_XML, ONNX_RAW


def command():
    return "openvino2onnx %s %s" % (IR_XML, ONNX_RAW)


def convert(xml=IR_XML, dst=ONNX_RAW):
    """执行转换；需在当前工作目录下能找到 xml 与同名 .bin。"""
    return subprocess.run("openvino2onnx %s %s" % (xml, dst),
                          shell=True, check=True)
