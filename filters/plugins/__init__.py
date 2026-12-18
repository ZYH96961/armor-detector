# -*- coding: utf-8 -*-
"""
插件自动发现：导入本包时，自动加载 plugins/ 下所有 .py 文件，
触发其中的 @register 装饰器，把插件注册到 base._REGISTRY。

新增插件只需：
  1. 在 plugins/ 下放一个 .py，继承 Filter 并用 @register 装饰
  2. 在 config.json 里用 name 引用它
无需改 run.py 或本文件——这就是"插件化"的意义。
"""

import os
import importlib.util

_HERE = os.path.dirname(os.path.abspath(__file__))


def load_all():
    for fn in sorted(os.listdir(_HERE)):
        if not fn.endswith(".py") or fn.startswith("__"):
            continue
        path = os.path.join(_HERE, fn)
        spec = importlib.util.spec_from_file_location("_filter_plugin_" + fn[:-3], path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)


load_all()
