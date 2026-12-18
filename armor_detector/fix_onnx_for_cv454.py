# -*- coding: utf-8 -*-
"""
把 openvino2onnx 导出的 opset 19 模型清洗成 OpenCV 4.5.4 能推理的版本。

清洗内容：
  1. 删掉 Resize 节点非标准的 axes 属性（opset 13 不接受）
  2. 消除 Identity 节点（老版 OpenCV 对它的处理有 bug）
  3. 常量折叠（把 131 个 Constant 折进 initializer，精简图）
  4. opset 19 -> 13，ir_version 9 -> 7

用法（容器内，和 0526.onnx 同目录）：
  python3 fix_onnx_for_cv454.py
产出：
  0526_cv45.onnx
"""

import onnx


def shape_str(value_info):
    dims = []
    for d in value_info.type.tensor_type.shape.dim:
        if d.HasField("dim_value"):
            dims.append(str(d.dim_value))
        elif d.HasField("dim_param"):
            dims.append("?" + d.dim_param)
        else:
            dims.append("?")
    return "[%s]" % ", ".join(dims)


def main():
    m = onnx.load("0526.onnx")

    print("=== input/output")
    for x in m.graph.input:
        print("  in :", x.name, shape_str(x))
    for x in m.graph.output:
        print("  out:", x.name, shape_str(x))

    # --- 1. 删 Resize 的 axes 属性（protobuf repeated field 必须用 del 逐个删）---
    removed = 0
    for n in m.graph.node:
        if n.op_type != "Resize":
            continue
        idx = 0
        while idx < len(n.attribute):
            if n.attribute[idx].name == "axes":
                del n.attribute[idx]
                removed += 1
            else:
                idx += 1
    print("=== removed %d 'axes' attribute(s)" % removed)

    # --- 2. 消除 Identity：把它的输入直接接到所有引用它输出的地方 ---
    id_map = {}
    for n in m.graph.node:
        if n.op_type == "Identity" and len(n.input) == 1 and len(n.output) == 1:
            id_map[n.output[0]] = n.input[0]
    for n in m.graph.node:
        for i in range(len(n.input)):
            if n.input[i] in id_map:
                n.input[i] = id_map[n.input[i]]
    for o in m.graph.output:
        if o.name in id_map:
            o.name = id_map[o.name]
    for n in list(m.graph.node):
        if n.op_type == "Identity" and len(n.input) == 1 and len(n.output) == 1:
            m.graph.node.remove(n)
    print("=== eliminated %d Identity node(s)" % len(id_map))

    # --- 3. 常量折叠（onnx 1.23 若没有 optimizer 模块就跳过）---
    try:
        from onnx import optimizer
        passes = [
            "eliminate_identity",
            "fold_constants",
            "extract_constant_to_initializer",
            "eliminate_deadend",
        ]
        before = len(m.graph.node)
        m = optimizer.optimize(m, passes)
        print("=== optimizer: %d -> %d nodes" % (before, len(m.graph.node)))
    except Exception as e:
        print("=== optimizer SKIP:", type(e).__name__, e)

    # --- 4. 写 opset 13 / ir 7 ---
    for oi in m.opset_import:
        if oi.domain == "":
            print("=== opset %d -> 13" % oi.version)
            oi.version = 13
    m.ir_version = 7

    try:
        onnx.checker.check_model(m)
        print("=== checker OK")
    except Exception as e:
        print("=== checker WARN:", type(e).__name__, e)

    dst = "0526_cv45.onnx"
    onnx.save(m, dst)
    print("=== SAVED", dst)


if __name__ == "__main__":
    main()
