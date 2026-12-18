
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "verify.inspect")

# -*- coding: utf-8 -*-
"""
【验证 ①】诊断 ONNX 的 opset、算子分布、输入输出名。

做什么：
  onnx.load 后打印 opset_import / ir_version / 各算子计数 / 输入输出名。
  再试一次 version_converter.convert_version(m, 13) 看能否直接降级。

为什么先看这些：
  openvino2onnx 产出的是 opset 19 / ir_version 9，而容器自带 OpenCV 4.5.4
  只可靠支持到 opset 13。不先诊断就不知道要不要走 compat/ 的清洗流程。
  算子分布还能暴露 Resize / Identity 这类老版 OpenCV 处理有问题的节点。

输出：
  终端诊断信息；成功时另存 0526_op13.onnx（这一步经常失败，属预期）。
"""

from collections import Counter
from config import ONNX_RAW, ONNX_OP13


def shape_str(value_info):
    """把 ValueInfo 的 shape 拼成 [1, 3, 640, 640] 这种可读形式。"""
    dims = []
    for d in value_info.type.tensor_type.shape.dim:
        if d.HasField("dim_value"):
            dims.append(str(d.dim_value))
        elif d.HasField("dim_param"):
            dims.append("?" + d.dim_param)
        else:
            dims.append("?")
    return "[%s]" % ", ".join(dims)


def inspect(path=ONNX_RAW):
    import onnx  # 延迟导入：--print 阶段还没装 onnx
    m = onnx.load(path)

    log.info("=== opset ===")
    for oi in m.opset_import:
        log.info("  domain=%r version=%d" % (oi.domain, oi.version))
    log.info("ir_version = %s" % (m.ir_version))

    ops = Counter(n.op_type for n in m.graph.node)
    log.info("=== operators ===")
    for op, cnt in ops.most_common():
        log.info("  %-20s %d" % (op, cnt))

    log.info("=== input/output ===")
    for x in m.graph.input:
        log.info("  in : %s %s" % (x.name, shape_str(x)))
    for x in m.graph.output:
        log.info("  out: %s %s" % (x.name, shape_str(x)))

    log.info("=== try version_converter -> opset 13 ===")
    try:
        from onnx import version_converter
        m13 = version_converter.convert_version(m, 13)
        onnx.save(m13, ONNX_OP13)
        log.info("SAVED %s" % (ONNX_OP13))
    except Exception as e:
        log.important("DOWNGRADE FAILED: %s %s" % (type(e).__name__, e))
        log.info("  -> 属预期：新算子无法自动降级，改用 compat/ 手动清洗")
