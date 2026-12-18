
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "compat.fold_constants")

# -*- coding: utf-8 -*-
"""
【兼容清洗 ③】常量折叠，把 Constant 节点折进 initializer。

做什么：
  onnx.optimizer.optimize 依次跑：
    eliminate_identity → fold_constants → extract_constant_to_initializer → eliminate_deadend

为什么要折：
  导出的图里有 131 个 Constant 节点，每个都带着自己的权重张量。
  折进 initializer 后图更精简，老版 OpenCV 读取时不用处理散落的 Constant。

  注意 onnx 1.23 在某些环境里没有 optimizer 模块，这时候跳过即可，
  不影响前两步和 opset 降级。

输出：
  原地修改（或替换）model，返回 (before_nodes, after_nodes)；不可用时返回 None。
"""

PASSES = [
    "eliminate_identity",
    "fold_constants",
    "extract_constant_to_initializer",
    "eliminate_deadend",
]


def fold(model):
    try:
        from onnx import optimizer
    except Exception as e:
        log.info("  optimizer SKIP: %s %s" % (type(e).__name__, e))
        return None

    before = len(model.graph.node)
    optimized = optimizer.optimize(model, PASSES)
    return before, len(optimized.graph.node), optimized
