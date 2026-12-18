# -*- coding: utf-8 -*-
"""
【后处理 ③】颜色：col 9~12 argmax → 蓝/红，用于敌我识别与打击目标选择。

做什么：
  对第 9~12 列取 argmax 得到颜色 index（0=蓝，1=红），
  同时把最大响应值返回，供误判过滤用。

为什么要 argmax 而不是 softmax：
  这几列是互斥分类得分，argmax 只看谁最大，softmax 不改变最大下标，
  省一步计算。

为什么还要返回 color_resp（最大响应值）：
  实测发现：真装甲板颜色响应 +6 左右，而椅子误判只有 +0.45（极弱）。
  模型对非装甲板其实"心里没数"——颜色头几乎不激活。用响应强度
  就能把这类误判干掉，比单看颜色 index 更本质。见 valid_color()。

敌我识别：
  机器人赛事里蓝方/红方对抗，color 决定该装甲板属于敌方还是我方。
  自瞄通常只打敌方颜色，这一步的输出是后续决策层的输入。
"""

import numpy as np

COLOR_NAME = {0: "蓝(B)", 1: "红(R)"}


def parse_color(r):
    """返回 (color_index, color_response)。"""
    raw = r[9:13]
    idx = int(np.argmax(raw))
    resp = float(np.max(raw))
    return idx, resp


def valid_color(color, color_resp, resp_min):
    """
    颜色合法性 + 响应强度过滤。
    color 必须是 0/1（README 定义只有蓝红两类），且响应不能太弱。
    resp_min=None 表示关闭强度过滤。
    """
    if color not in (0, 1):
        return False
    if resp_min is not None and color_resp < resp_min:
        return False
    return True
