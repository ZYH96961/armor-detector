# -*- coding: utf-8 -*-
"""
【环境准备 ①】确认模型文件就位；只在必要时挂盘 / 复制。

做什么：
  先看当前目录（或 /home/zyh/official_data/model）里有没有 0526.xml + 0526.bin，
  有就直接跳过，不碰 /mnt/c。
  没有的话：WSL 下 /mnt/c 由系统自动挂载，直接 cp 即可；
  只有在纯 Docker 容器里才需要 mount -t drvfs C: /mnt/c。

为什么要改（用户实测踩坑）：
  分享页里的 `mount -t drvfs` 是 Docker 容器的做法。当前实际环境是 **WSL Ubuntu**
  （提示符 root@DESKTOP-...，系统 Python 3.10），执行那条命令会报：
      mount: /mnt/c: unknown filesystem type 'drvfs'
  而模型文件本来就已在 model/ 目录下（verify / compat 都能直接读到 0526.onnx），
  这一步完全没必要。原来的 subprocess.run(check=True) 还让整个 all 流程中断。

输出：
  (ready: bool, msg: str)
"""

import os
from config import DATA_SRC, WIN_SHARE, IR_XML, IR_BIN
from env_setup._shell import run


def commands():
    """教学展示用：分享页里的原始命令（Docker 容器做法，WSL 下会自动跳过）。"""
    return [
        "mkdir -p /mnt/c && mount -t drvfs C: /mnt/c",
        'cp -r "%s" %s' % (WIN_SHARE, DATA_SRC),
    ]


def _files_ready():
    """模型两个文件是否已就位（当前目录优先，再看目标 model 目录）。"""
    for base in (os.getcwd(), os.path.join(DATA_SRC, "model")):
        if (os.path.isfile(os.path.join(base, IR_XML)) and
                os.path.isfile(os.path.join(base, IR_BIN))):
            return True
    return False


def ensure_ready():
    """幂等地保证模型文件可用；返回 (是否就绪, 说明)。"""
    if _files_ready():
        return True, "0526.xml + 0526.bin 已就位，跳过挂盘/复制"

    if os.path.isdir("/mnt/c") and os.path.isdir(WIN_SHARE):
        ok = run('cp -r "%s" %s' % (WIN_SHARE, DATA_SRC))
        return (ok and _files_ready()), (
            "/mnt/c 已由 WSL 自动挂载，直接复制完成" if ok
            else "复制失败，请手动把 official_data 放进容器")

    ok = run("mkdir -p /mnt/c && mount -t drvfs C: /mnt/c")
    if ok:
        ok = run('cp -r "%s" %s' % (WIN_SHARE, DATA_SRC))
    return (ok and _files_ready()), (
        "drvfs 挂载 + 复制完成" if ok else
        "无法访问 Windows C 盘；WSL 下属正常，请确认模型文件已在 model/ 目录")
