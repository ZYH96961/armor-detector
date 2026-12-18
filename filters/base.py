# -*- coding: utf-8 -*-
"""
滤波插件基类与注册表。

设计约定（所有滤波插件必须遵守）：
  1. 继承 Filter，实现 filter(value, dt) -> float（单步递推）
  2. 在类体里声明 name / description / params（参数默认值与说明）
  3. 通过 register() 装饰器注册；run.py 按 config.json 的 name 查找并实例化

为什么用"单步递推"接口：
  视觉/控制是逐帧到达的流式数据，卡尔曼/EMA/低通天然是递推式。
  统一成 filter(value, dt) 后，既能在线实时调用，也能离线批处理
  （apply_sequence 只是循环调用 filter），一套代码两用。
"""

from collections import OrderedDict


class Filter:
    """滤波插件基类。子类实现 filter() 并声明元信息。"""

    name = "base"
    description = "基类，不可直接使用"
    # params: {参数名: (默认值, 说明)}
    params = {}

    def __init__(self, **kwargs):
        self.cfg = dict(self.params)
        for key, (default, _) in self.params.items():
            self.cfg[key] = kwargs.get(key, default)
        # 允许传入未声明的参数（宽松），但给出提示由子类自行忽略
        for key in kwargs:
            if key not in self.cfg:
                self.cfg[key] = kwargs[key]
        self.reset()

    def reset(self):
        """重置内部状态。子类必须实现。"""
        raise NotImplementedError

    def filter(self, value, dt=1.0):
        """对单个新采样值递推，返回滤波后值。子类必须实现。"""
        raise NotImplementedError

    def apply_sequence(self, values, dts=None):
        """批处理：对序列逐点滤波。values 可含 None（缺失帧），此时透传 None 且不更新状态。"""
        out = []
        if dts is None:
            dts = [1.0] * len(values)
        for v, dt in zip(values, dts):
            if v is None:
                out.append(None)
                continue
            out.append(self.filter(float(v), float(dt)))
        return out

    def describe(self):
        ps = ", ".join("%s=%s" % (k, self.cfg[k]) for k in self.params)
        return "%s(%s)" % (self.name, ps)


# ---- 注册表 ----
_REGISTRY = OrderedDict()


def register(cls):
    """装饰器：注册滤波插件类。"""
    _REGISTRY[cls.name] = cls
    return cls


def _ensure_plugins_loaded():
    """懒加载插件：单独 import base 使用 API 时，也能自动发现插件。"""
    if not _REGISTRY:
        import plugins  # noqa: F401  触发自动发现与注册


def get_filter(name, **kwargs):
    """按名字创建滤波实例；先确保插件已加载，未注册才抛 KeyError。"""
    _ensure_plugins_loaded()
    if name not in _REGISTRY:
        raise KeyError("未注册的滤波插件: %s（可用: %s）" % (name, list(_REGISTRY)))
    return _REGISTRY[name](**kwargs)


def list_filters():
    """返回已注册插件的元信息列表，供 --list 展示。"""
    _ensure_plugins_loaded()
    return [
        {
            "name": cls.name,
            "description": cls.description,
            "params": {k: v[0] for k, v in cls.params.items()},
        }
        for cls in _REGISTRY.values()
    ]
