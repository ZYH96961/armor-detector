# -*- coding: utf-8 -*-
"""
【统一日志框架】所有阶段共用：控制台只显示重要信息，细节按模块写入 logs/。

做什么：
  get_logger(stage, module) 返回一个配置好的 logger：
    - 控制台 handler：只放行 IMPORTANT 级别（验收结论/PASS/FAIL/错误/输出路径），
      避免每帧细节刷屏；
    - 文件 handler：放行 INFO 及以上，写到 logs/<阶段>/<功能模块>/<模块>.log，
      按阶段→功能→模块三级分类，方便定位。

为什么：
  阶段 2~6 原先用 print 把"每帧 X 目标""旋转往返误差"等细节全打到控制台，
  真正要紧的验收结论反而被淹没。教学场景需要：控制台干净、结论醒目，
  细节可查（分模块日志文件）。用标准 logging 而非自造轮子，级别可控。

日志级别约定（调用方怎么写）：
  log.important(msg)  —— 影响程序是否正常/验收结论：控制台 + 文件都显示
                         （PASS/FAIL、错误、输出产物路径、用法提示）
  log.info(msg)       —— 运行细节：只进文件（每帧、自检分项、参数、进度）
  log.warning(msg)    —— 警告（可能影响结果）：控制台 + 文件
  log.error(msg)      —— 错误：控制台 + 文件
  print()             —— 仅用于 argparse --help 等纯交互文本（不进日志）

输入输出：
  get_logger(stage, module) -> logging.Logger
  stage: 阶段名如 "阶段4_PnP"；module: 模块名如 "main" / "report" / "solve"
  日志根目录 = 本文件所在目录/logs/，可用 LOG_ROOT_ENV 环境变量覆盖。
"""

import os
import logging
import datetime

# 自定义 IMPORTANT 级别（介于 INFO 20 与 WARNING 30 之间，取 25）
IMPORTANT = 25
logging.addLevelName(IMPORTANT, "IMPORTANT")


def _important(self, message, *args, **kwargs):
    if self.isEnabledFor(IMPORTANT):
        self._log(IMPORTANT, message, args, **kwargs)


logging.Logger.important = _important

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_ROOT = os.environ.get("ARMOR_LOG_ROOT", os.path.join(HERE, "logs"))

# 控制台格式：只打印消息本身，干净
CONSOLE_FMT = "%(message)s"
# 文件格式：带时间、级别、模块名，便于分模块定位
FILE_FMT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

_configured = {}  # (stage, module) -> logger，避免重复加 handler


def get_logger(stage, module):
    """按 阶段/功能/模块 三级分类返回 logger。

    stage   例如 "阶段4_PnP"
    module  例如 "main"、"report"、"corner_source.detect_adapter"
    """
    name = "%s.%s" % (stage, module)
    key = (stage, module)
    if key in _configured:
        return _configured[key]

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)   # 全局最低：INFO 及以上才产生记录
    logger.propagate = False        # 不冒泡到 root，避免重复输出
    # 清掉可能已有的 handler（同一进程重复初始化时）
    for h in list(logger.handlers):
        logger.removeHandler(h)

    # —— 控制台 handler：只放行 IMPORTANT 及以上 ——
    ch = logging.StreamHandler()
    ch.setLevel(IMPORTANT)
    ch.setFormatter(logging.Formatter(CONSOLE_FMT))
    logger.addHandler(ch)

    # —— 文件 handler：日志按 阶段/功能模块/模块.log 分类 ——
    # module 里的点号转成子目录：corner_source.detect_adapter -> corner_source/detect_adapter.log
    parts = module.split(".")
    log_dir = os.path.join(LOG_ROOT, stage, *parts[:-1])
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, parts[-1] + ".log")
    fh = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    fh.setLevel(logging.INFO)
    fh.setFormatter(logging.Formatter(FILE_FMT, datefmt="%Y-%m-%d %H:%M:%S"))
    logger.addHandler(fh)

    # 每次运行写一条分隔，方便区分多次运行
    logger.info("=== %s %s ===" % (name, datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    _configured[key] = logger
    return logger


# 阶段名常量（各阶段 main.py 引用，避免手写字符串不一致）
STAGE_DETECT = "阶段2_检测"
STAGE_SYNC = "阶段3_同步"
STAGE_PNP = "阶段4_PnP"
STAGE_TF = "阶段5_坐标TF"
STAGE_FOXGLOVE = "阶段6_Foxglove"
STAGE_IR = "阶段1_ONNX转换"
