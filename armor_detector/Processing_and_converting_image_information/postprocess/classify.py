# -*- coding: utf-8 -*-
"""
【后处理 ④】类别：col 13~21 argmax → 装甲板类型（1~5 / outpost / sentry / base）。

做什么：
  对第 13~21 共 9 列取 argmax，得到 class index，再查表翻译成名字。

为什么 9 类：
  label.txt 定义了 9 行：1,2,3,4,5,outpost,sentry,base,negative。
  数字表示英雄/步兵等的装甲板编号，后三类是前哨站/哨兵/基地。
  类别决定 PnP 用哪套物点尺寸（小装甲 0.135×0.055 m / 大装甲 0.225×0.055 m）。

关键坑：类别是 1-based，不是 0-based！
  诊断证据（debug_output.py）：装甲板上印"3"，r[13:22] 的 argmax 恰好是 3。
  说明模型输出 index 3 就代表数字"3"，index 0 是背景/未使用。
  若按常规 0-based 查 ["1","2","3",...]，会把 3 错显示成"4"。
  所以 config.py 的 CLASSES 首位放了占位符 "bg"，让 class_name(3)="3"。
"""

import numpy as np

from config import class_name as _class_name


def parse_class(r):
    """返回 class index（1-based）。"""
    return int(np.argmax(r[13:22]))


def class_name(idx):
    return _class_name(idx)
