# -*- coding: utf-8 -*-
"""
【标定 ②】装甲板物理尺寸读取 + 类别→尺寸映射。

做什么：
  load_armor_sizes() 从 armor_params.yaml 读小/大装甲宽高（单位 m）；
  class_to_size() 按检测出的类别选对应尺寸，或由命令行强制统一尺寸。

为什么：
  PnP 的物点边长来自真实物理尺寸，读错单位（mm 当 m）距离会差 1000 倍。
  yaml 里已写好 m，直接用即可；类别到尺寸的映射是教学默认，可按需改。

输入输出：
  load_armor_sizes(config_dir) -> {"small": (w,h), "large": (w,h)}
  class_to_size(cls, sizes, forced=None) -> (w, h)
"""

import os
from config import read_yaml


def load_armor_sizes(config_dir):
    """读 armor_params.yaml → {"small": (w,h), "large": (w,h)}，单位 m。"""
    d = read_yaml(os.path.join(config_dir, "armor_params.yaml"))
    out = {}
    for key in ("small_armor", "large_armor"):
        c = d[key]
        short = "small" if key == "small_armor" else "large"
        out[short] = (float(c["width"]), float(c["height"]))
    return out


def class_to_size(cls, sizes, forced=None):
    """
    类别 → 尺寸。默认 1~5 小装甲、6~8（前哨/哨兵/基地）大装甲。
    真实车 1 号英雄可能是大装甲，改这里即可；forced 由 --armor-type 覆盖。
    """
    if forced:
        return sizes[forced]
    return sizes["large"] if int(cls) >= 6 else sizes["small"]
