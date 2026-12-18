# -*- coding: utf-8 -*-
"""
【环境准备 ④】给 onnx 补一个 mapping.py，把旧接口转发到新版 _mapping。

做什么：
  在 onnx 包目录下写 mapping.py，内容只有一行：from onnx._mapping import *

为什么非补不可：
  第一次转换直接报 ModuleNotFoundError: No module named 'onnx.mapping'。
  原因是 onnx 1.20 起移除了 onnx.mapping，而装的是 1.23.2；
  openvino2onnx 1.0.4 内部还在 import 这个老模块。

  试过降级 onnx 到 1.19.1：Python 3.14 没有对应 wheel，源码编译缺依赖，失败。
  报错里的提示 `Did you mean: _mapping?` 正好给出了出路——写个转发文件即可。

输出：
  返回写出的 mapping.py 绝对路径（可打印核对）。
"""

import os
from config import MAPPING_PATCH


def command():
    """等价的 shell 单行写法，供 main.py --print 展示。"""
    return (
        'python3 -c "import onnx, os; open(os.path.join(os.path.dirname(onnx.__file__), '
        "'mapping.py'), 'w').write(%s)\"" % repr(MAPPING_PATCH)
    )


def patch():
    import onnx  # 延迟导入：--print 阶段还没装 onnx，不能在这里 import
    path = os.path.join(os.path.dirname(onnx.__file__), "mapping.py")
    with open(path, "w") as f:
        f.write(MAPPING_PATCH)
    return path
