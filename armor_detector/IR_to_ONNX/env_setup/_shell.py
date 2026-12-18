
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "env_setup._shell")

# -*- coding: utf-8 -*-
"""内部工具：执行命令但失败时只警告、不中断整个流程。"""

import subprocess


def run(cmd):
    """执行一条 shell 命令；返回 True/False，失败打印警告（环境准备多为幂等/可选步骤）。"""
    ret = subprocess.run(cmd, shell=True)
    if ret.returncode != 0:
        log.info("   [WARN] 命令失败 (exit %d): %s" % (ret.returncode, cmd))
        return False
    return True
