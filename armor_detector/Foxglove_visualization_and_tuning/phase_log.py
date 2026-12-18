# -*- coding: utf-8 -*-
"""【阶段6_Foxglove日志入口】把 armor_detector 根加入 sys.path 并 re-export 统一日志 API。

做什么：各阶段模块 from phase_log import get_logger, STAGE_FOXGLOVE；
        STAGE_FOXGLOVE 是本阶段的阶段名，日志文件写到 logs/阶段6_Foxglove/<功能模块>/<模块>.log。
为什么：入口可能在任意 cwd 运行，这里 bootstrap 保证 logging_config 总能导入，
        且与阶段2自带的 config.py 不冲突（文件名叫 phase_log 不叫 logging）。
"""
import os
import sys

_ARMOR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ARMOR not in sys.path:
    sys.path.insert(0, _ARMOR)

from logging_config import get_logger, STAGE_FOXGLOVE  # noqa: E402
