# -*- coding: utf-8 -*-
"""
滑动平均滤波（Simple Moving Average, SMA）。

原理：
    y_t = (x_t + x_{t-1} + ... + x_{t-N+1}) / N
  用一个长度为 N 的窗口取算术平均，窗口滑动时移除最旧、加入最新。

为什么选它：
  - 概念最简单、最直观，适合"数据本身在某个均值附近、无剧烈机动"的场景
  - 对所有窗口内样本等权，对**周期性噪声**和**白噪声**抑制稳定
  - 缺点：需要 O(N) 内存；N 越大滞后越明显（对阶跃响应慢）

参数：
  window  窗口长度 N，越大越平滑、滞后越大。常用 3~10
"""

import sys
import os
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from base import Filter, register


@register
class MovingAverageFilter(Filter):
    name = "moving_average"
    description = "滑动平均：窗口内等权平均，简单稳定，适合白噪声"
    params = {
        "window": (5, "窗口长度 N（整数≥1），越大越平滑、滞后越大"),
    }

    def reset(self):
        self._buf = deque()
        self._sum = 0.0

    def filter(self, value, dt=1.0):
        n = int(self.cfg["window"])
        if n < 1:
            raise ValueError("moving_average.window 必须 ≥1，当前=%s" % n)
        self._buf.append(value)
        self._sum += value
        if len(self._buf) > n:
            self._sum -= self._buf.popleft()
        return self._sum / len(self._buf)
