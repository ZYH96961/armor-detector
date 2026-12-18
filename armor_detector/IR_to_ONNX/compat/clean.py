
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "compat.clean")

# -*- coding: utf-8 -*-
"""
【兼容清洗 · 串联】把上面四步按序跑完，等价于旧的 fix_onnx_for_cv454.py。

做什么：
  load 0526.onnx → 删 Resize axes → 消 Identity → 常量折叠 → 降 opset/ir → save

为什么单独留一个串联文件：
  四步各自独立、可单独调试；但日常只需要一条命令出 0526_cv45.onnx，
  于是这里把它包起来，main.py 的 compat 阶段只调这一个入口。

输出：
  0526_cv45.onnx（容器 OpenCV 4.5.4 可直接 readNetFromONNX）。
"""

from config import ONNX_RAW, ONNX_CLEAN
from compat.remove_resize_axes import remove
from compat.eliminate_identity import eliminate
from compat.fold_constants import fold
from compat.downgrade_opset import downgrade
from verify.inspect import shape_str


def clean(src=ONNX_RAW, dst=ONNX_CLEAN):
    import onnx  # 延迟导入：--print 阶段还没装 onnx
    m = onnx.load(src)

    log.info("=== input/output")
    for x in m.graph.input:
        log.info("  in : %s %s" % (x.name, shape_str(x)))
    for x in m.graph.output:
        log.info("  out: %s %s" % (x.name, shape_str(x)))

    log.info("=== ① remove Resize axes: %d" % remove(m))
    log.info("=== ② eliminate Identity: %d" % eliminate(m))

    folded = fold(m)
    if folded:
        before, after, m = folded
        log.info("=== ③ fold_constants: %d -> %d nodes" % (before, after))
    else:
        log.info("=== ③ fold_constants SKIP (保持原模型)")

    log.info("=== ④ downgrade + save")
    downgrade(m, dst)
    log.info("=== SAVED %s" % (dst))
    return dst


if __name__ == "__main__":
    clean()
