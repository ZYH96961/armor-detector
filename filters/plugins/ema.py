# -*- coding: utf-8 -*-
"""
EMA 指数移动平均滤波（Exponential Moving Average）。

原理：
    y_t = α · x_t + (1 - α) · y_{t-1}
  其中 α∈(0,1]。展开后权重按几何级数衰减，越近的样本权重越大：
    y_t = α·x_t + α(1-α)·x_{t-1} + α(1-α)²·x_{t-2} + ...
  等效为一阶低通，但只用当前值和上一次输出，无需保存历史窗口。

为什么选它：
  - 计算量 O(1)、内存 O(1)，适合逐帧实时流水线（视觉节点 10~30Hz）
  - 对缓慢漂移的目标位姿抑制高频抖动效果好
  - 响应快（相比等长滑动平均，同样平滑度下滞后更小）

参数：
  alpha  平滑系数，越大越跟手、越小越平滑。常用 0.2~0.5
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from base import Filter, register


@register
class EMAFilter(Filter):
    name = "ema"
    description = "指数移动平均：O(1) 递推，实时性好，抑制高频抖动"
    params = {
        "alpha": (0.3, "平滑系数 (0,1]，越大越跟随、越小越平滑"),
    }

    def reset(self):
        self._y = None

    def filter(self, value, dt=1.0):
        a = self.cfg["alpha"]
        if not (0.0 < a <= 1.0):
            raise ValueError("ema.alpha 必须在 (0,1]，当前=%s" % a)
        if self._y is None:
            self._y = value          # 首帧直接采用，避免从 0 起步的启动偏置
        else:
            self._y = a * value + (1.0 - a) * self._y
        return self._y
