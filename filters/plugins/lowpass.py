# -*- coding: utf-8 -*-
"""
一阶低通滤波（RC 低通 / 时间常数形式）。

原理（离散化 RC 电路）：
    α = dt / (RC + dt)
    y_t = y_{t-1} + α · (x_t - y_{t-1})
  其中 RC 是时间常数（秒），dt 是采样间隔（秒）。

与 EMA 的关系与区别：
  数学上低通就是 EMA 的另一种参数化：α_ema = dt/(RC+dt)。
  但低通用"物理时间常数 RC"表达，含义更直观——RC 越大，
  信号中高于 1/(2πRC) 的频率成分被衰减得越多，与采样率解耦。
  当采样率变化时，固定 RC 的响应保持一致，而固定 α 的 EMA 会变。

为什么选它：
  - 需要按"实际物理时间"而非"帧数"控制平滑程度时（如不同帧率下一致的手感）
  - 参数有明确物理意义，便于调参和文档化

参数：
  rc       时间常数（秒），越大越平滑。常用 0.05~0.3
  dt       采样间隔（秒）；若传入序列的 dts 则优先用实时 dt
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from base import Filter, register


@register
class LowPassFilter(Filter):
    name = "lowpass"
    description = "一阶RC低通：按时间常数控制平滑，与采样率解耦"
    params = {
        "rc": (0.1, "时间常数（秒），越大越平滑"),
        "dt": (0.02, "默认采样间隔（秒），序列提供 dts 时以实际 dt 为准"),
    }

    def reset(self):
        self._y = None

    def filter(self, value, dt=1.0):
        rc = self.cfg["rc"]
        if rc <= 0:
            raise ValueError("lowpass.rc 必须 >0，当前=%s" % rc)
        # dt<=0 时用默认采样间隔（兼容没有时间信息的调用）
        step = dt if (dt is not None and dt > 0) else float(self.cfg["dt"])
        a = step / (rc + step)
        if self._y is None:
            self._y = value
        else:
            self._y = self._y + a * (value - self._y)
        return self._y
