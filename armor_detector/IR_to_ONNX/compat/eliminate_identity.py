# -*- coding: utf-8 -*-
"""
【兼容清洗 ②】消除 Identity 节点，把它的输入直接接到所有引用输出的地方。

做什么：
  建一张 out_name -> in_name 的映射，改写所有引用 Identity 输出的输入；
  同时改写 graph.output 的名字，最后把 Identity 节点从图中删掉。

为什么要消：
  Identity 在 ONNX 里是个空操作，但老版 OpenCV 的 dnn 对它的处理有 bug，
  会在 forward 阶段崩在 shape_utils.hpp。手动接直连后图更短、更稳。

输出：
  原地修改 model，返回消除的 Identity 节点数。
"""


def eliminate(model):
    id_map = {}
    for n in model.graph.node:
        if n.op_type == "Identity" and len(n.input) == 1 and len(n.output) == 1:
            id_map[n.output[0]] = n.input[0]

    for n in model.graph.node:
        for i in range(len(n.input)):
            if n.input[i] in id_map:
                n.input[i] = id_map[n.input[i]]
    for o in model.graph.output:
        if o.name in id_map:
            o.name = id_map[o.name]

    for n in list(model.graph.node):
        if n.op_type == "Identity" and len(n.input) == 1 and len(n.output) == 1:
            model.graph.node.remove(n)

    return len(id_map)
