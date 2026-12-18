# -*- coding: utf-8 -*-
"""
【环境准备 ②】必要时用 get-pip.py 装 pip（已安装则自动跳过）。

做什么：
  curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
  python3 /tmp/get-pip.py --break-system-packages

为什么原来的容器要这么装：
  那台容器是 22.04 Humble + Python 3.14.4（非标准），apt 因 DNS 不通装不了，
  ensurepip 又被 externally-managed-environment 禁用，只有 get-pip.py 能绕过。

  当前实际环境是 WSL Ubuntu + Python 3.10，通常自带 pip，这一步会自动跳过。
  若确实需要新装，装好后所有 pip 命令都要带 --break-system-packages。

输出：
  is_installed() -> bool；命令列表供 --print 展示。
"""

import importlib.util


def is_installed():
    try:
        return importlib.util.find_spec("pip") is not None
    except Exception:
        return False


def commands():
    return [
        "curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py",
        "python3 /tmp/get-pip.py --break-system-packages",
    ]
