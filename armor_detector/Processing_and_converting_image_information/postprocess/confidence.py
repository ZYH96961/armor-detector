# -*- coding: utf-8 -*-
"""
【后处理 ①】置信度：判断"这个候选是不是真的装甲板"。

做什么：
  对输出第 8 列做 sigmoid，得到 0~1 的概率，低于阈值就丢弃。

为什么要 sigmoid：
  网络最后一层输出的是 logit（任意实数，可正可负，如 -3.2 或 +5.7），不是概率。
  sigmoid 把它压到 0~1 才能和阈值比较。直接拿 logit 跟 0.5 比会把大量负值的
  真目标全丢掉——这是最容易犯的错。

为什么阈值默认 0.5：
  实测真目标置信度 91~97%，误判地板 51%。0.5 能留住真目标；
  但地板 51% 刚好过线，所以还需要额外过滤（见 filter_fp.py 的饱和度判据）。
"""

import numpy as np


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def confidence(r):
    """r: 单行 22 维输出 → 0~1 的置信度概率"""
    return float(sigmoid(r[8]))


def pass_threshold(conf, th):
    return conf >= th
