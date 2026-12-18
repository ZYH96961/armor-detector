# -*- coding: utf-8 -*-
"""
【角点来源 ①】找阶段 2 的 detect() 并统一调用接口。

做什么：
  按优先级找检测实现：单体 detector_py.py → 模块化目录
  Processing_and_converting_image_information/main.py，找到后返回可调用的 detect。

为什么：
  阶段 2 有两套并存的实现（早期单体、后来模块化）。PnP 不重复造检测轮子，
  直接复用它，保证角点与阶段 2 完全一致。两套的返回类型不同（四元组 vs Armor
  对象），适配层把它们统一成 (pts, conf, cls, color)。

输入输出：
  load_detect_fn() -> (detect_fn, 来源说明字符串)
  detect_fn(net, bgr, conf_th, sat_min) -> [(pts4x2, conf, cls, color), ...]
"""

import os
import sys

from config import ARMOR_DIR


def load_detect_fn():
    """按优先级找 detect()，返回 (detect_fn, src_desc)。"""
    sys.path.insert(0, ARMOR_DIR)  # 让 detector_py / 模块化目录可导入
    try:
        import detector_py
        return detector_py.detect, "detector_py.py"
    except ImportError:
        sys.modules.pop("detector_py", None)  # 清掉失败残留

    mod_dir = os.path.join(ARMOR_DIR, "Processing_and_converting_image_information")
    if os.path.isdir(mod_dir):
        sys.path.insert(0, mod_dir)
        # ★ 关键（WSL 容器实测踩坑）：PnP_solving 自己也有一份 config.py，
        # 启动时已缓存进 sys.modules['config']。阶段 2 模块化 main.py 用绝对导入
        # `from config import CONF_TH`，会命中这个缓存而报 ImportError（容器里没有
        # 单体 detector_py.py，才会走到这条回退分支，Windows 本地一直走单体所以没暴露）。
        # 处理：加载阶段 2 前先摘掉 config 缓存，让它从 mod_dir 导入自己的 config.py；
        #       加载完再恢复，避免污染 PnP_solving 后续对 config 的使用。
        saved_config = sys.modules.pop("config", None)
        try:
            # 模块化版的 detect 签名 (net, bgr, conf_th, sat_min, color_resp_min)
            import main as mod_main
        finally:
            sys.modules.pop("config", None)  # 丢掉阶段 2 注入的 config
            if saved_config is not None:
                sys.modules["config"] = saved_config  # 恢复 PnP_solving 的 config

        def detect_adapter(net, bgr, conf_th=0.5, sat_min=60.0):
            out = mod_main.detect(net, bgr, conf_th=conf_th, sat_min=sat_min)
            # Armor 对象 → 与单体版一致的四元组
            return [(a.pts, a.conf, a.cls, a.color) for a in out]

        return detect_adapter, "Processing_and_converting_image_information/main.py"
    raise RuntimeError("找不到阶段 2 检测实现（detector_py.py 或模块化目录）")
