# -*- coding: utf-8 -*-
"""
【兼容清洗 ①】删掉 Resize 节点上非标准的 axes 属性。

做什么：
  遍历 graph.node，找到 op_type == "Resize" 的节点，删除名为 "axes" 的属性。

为什么要删：
  openvino2onnx 导出的 Resize 带了 axes 属性，但 opset 13 的 Resize 不接受它，
  OpenCV 4.5.4 解析到这个属性就报错。删掉后工具按默认的 NCHW 轴解释，行为一致。

  注意 protobuf 的 repeated field 不能按命中即删（索引会错位），
  必须命中时 del 当前下标、不命中才 idx += 1。

输出：
  原地修改 model.graph.node，返回删除的属性个数。
"""


def remove(model):
    removed = 0
    for n in model.graph.node:
        if n.op_type != "Resize":
            continue
        idx = 0
        while idx < len(n.attribute):
            if n.attribute[idx].name == "axes":
                del n.attribute[idx]
                removed += 1
            else:
                idx += 1
    return removed
