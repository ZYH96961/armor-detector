
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "compat.downgrade_opset")

# -*- coding: utf-8 -*-
"""
【兼容清洗 ④】把 opset 19 / ir 9 改写成 opset 13 / ir 7，并 checker + 保存。

做什么：
  遍历 opset_import，把默认域（domain == ""）的 version 改成 13；
  ir_version 改成 7；checker.check_model 兜底；onnx.save 写出目标文件。

为什么要手动改而不是用 version_converter：
  verify/inspect.py 里试过 convert_version(m, 13)，对新算子会失败。
  前几步已经把老版 OpenCV 不认识的写法消掉了，这里直接改版本号即可，
  等价于告诉 OpenCV「按 opset 13 的规则读这张图」。

输出：
  写出 dst（默认 0526_cv45.onnx），返回保存路径。
"""

from config import TARGET_OPSET, TARGET_IR_VERSION


def downgrade(model, dst):
    import onnx  # 延迟导入：--print 阶段还没装 onnx
    changed = 0
    for oi in model.opset_import:
        if oi.domain == "":
            oi.version = TARGET_OPSET
            changed += 1
    model.ir_version = TARGET_IR_VERSION
    log.info("  opset -> %d (%d domain), ir_version -> %d" %
          (TARGET_OPSET, changed, TARGET_IR_VERSION))

    try:
        onnx.checker.check_model(model)
        log.info("  checker OK")
    except Exception as e:
        log.info("  checker WARN: %s %s" % (type(e).__name__, e))

    onnx.save(model, dst)
    return dst
