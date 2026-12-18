
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "verify.check_spec")

# -*- coding: utf-8 -*-
"""
【验证 ②】按阶段 1 的规格表验收模型 shape。

做什么：
  核对输入 [1,3,640,640]（NCHW / RGB / 0~1）与输出最后一维 22。

为什么必须核对：
  22 列的后处理拆分（角点 col0~7 / 置信度 col8 / 颜色 col9~12 / 类别 col13~21）
  完全依赖这个shape。转换工具若悄悄改了布局，后面整条检测链全错，
  而且报错点会出现在后处理，很难回溯到模型转换。

输出：
  True/False，并打印逐项核对结果。
"""

from config import ONNX_RAW, EXPECT_INPUT_SHAPE, EXPECT_OUTPUT_LAST_DIM


def _dims(value_info):
    out = []
    for d in value_info.type.tensor_type.shape.dim:
        out.append(d.dim_value if d.HasField("dim_value") else -1)
    return out


def check(path=ONNX_RAW):
    import onnx  # 延迟导入：--print 阶段还没装 onnx
    m = onnx.load(path)
    ok = True

    log.info("=== 规格核对: %s" % (path))
    ins = list(m.graph.input)
    if len(ins) != 1:
        log.important("  [FAIL] 输入个数 %d，期望 1" % len(ins))
        ok = False
    else:
        dims = _dims(ins[0])
        good = dims == EXPECT_INPUT_SHAPE
        log.important("  %s 输入 %s  期望 %s (NCHW, RGB, 0~1)" %
              ("[OK]  " if good else "[FAIL]", dims, EXPECT_INPUT_SHAPE))
        ok = ok and good

    outs = list(m.graph.output)
    if len(outs) != 1:
        log.important("  [FAIL] 输出个数 %d，期望 1" % len(outs))
        ok = False
    else:
        dims = _dims(outs[0])
        good = len(dims) >= 2 and dims[-1] == EXPECT_OUTPUT_LAST_DIM
        log.important("  %s 输出 %s  期望 [1, N, %d]" %
              ("[OK]  " if good else "[FAIL]", dims, EXPECT_OUTPUT_LAST_DIM))
        ok = ok and good

    log.important("=== 结论: %s" % ("PASS" if ok else "FAIL"))
    return ok
