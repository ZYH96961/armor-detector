# -*- coding: utf-8 -*-
"""
一维卡尔曼滤波（常值模型 / 标量稳态 Kalman）。

原理（预测-更新两步循环）：
  预测：  x̂⁻ = x̂        P⁻ = P + Q
  更新：  K  = P⁻ / (P⁻ + R)
          x̂ = x̂⁻ + K · (z - x̂⁻)
          P  = (1 - K) · P⁻
  其中：
    z   观测量（本帧检测值）
    x̂   状态估计（滤波输出）
    P   估计协方差（不确定性）
    Q   过程噪声协方差（假设真实值本身变化多剧烈）
    R   观测噪声协方差（假设传感器/检测有多不准）
    K   卡尔曼增益，自动平衡"信预测"还是"信测量"

为什么选它：
  - 相比 EMA/SMA 的固定权重，卡尔曼增益 K 是**自适应**的：
    观测噪声大时更信预测（平滑），目标机动时更信观测（跟手）
  - 有明确的概率解释，能给估计附带不确定性 P
  - 是跟踪/预测场景的标准做法（RoboMaster 自瞄预测目标位姿）

参数：
  q   过程噪声 Q，越大越相信观测、响应越快。常用 1e-4~1e-1
  r   观测噪声 R，越大越相信预测、越平滑。常用 1e-2~1
  p0  初始协方差，影响收敛速度，默认 1.0

适用提示：
  本实现是"常值模型"（假设目标缓慢变化），适合位姿平滑。
  若要做**速度预测**（打提前量），需换成带速度的二维状态模型。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from base import Filter, register


@register
class KalmanFilter(Filter):
    name = "kalman"
    description = "一维卡尔曼：自适应增益，噪声/机动自动权衡，跟踪预测标准方法"
    params = {
        "q": (0.01, "过程噪声协方差 Q，越大越跟手"),
        "r": (0.1, "观测噪声协方差 R，越大越平滑"),
        "p0": (1.0, "初始估计协方差，影响收敛速度"),
    }

    def reset(self):
        self._x = None       # 状态估计
        self._p = float(self.cfg["p0"])

    def filter(self, value, dt=1.0):
        q = float(self.cfg["q"])
        r = float(self.cfg["r"])
        if r <= 0:
            raise ValueError("kalman.r 必须 >0，当前=%s" % r)
        if self._x is None:
            self._x = value
            return self._x
        # 预测
        p_minus = self._p + q
        # 更新
        k = p_minus / (p_minus + r)
        self._x = self._x + k * (value - self._x)
        self._p = (1.0 - k) * p_minus
        return self._x
