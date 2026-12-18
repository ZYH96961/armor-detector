
from phase_log import get_logger, STAGE_IR  # noqa: E402
log = get_logger(STAGE_IR, "main")

# -*- coding: utf-8 -*-
"""
主程序（树状结构的根）——串联：环境准备 → IR 转 ONNX → 验证 → OpenCV 4.5.4 兼容清洗。

目录树（每个节点对应一个 .py 文件）：
    main.py                     根：流程总控（阶段选择 / --print 只打印命令）
    ├── config.py               全局参数（文件名、版本、目标规格）
    ├── env_setup/              【环境准备】幂等：已就位/已安装的自动跳过
    │   ├── mount_drive.py      ① 确认模型文件就位（必要时才挂盘/复制）
    │   ├── install_pip.py      ② 装 pip（get-pip.py + --break-system-packages）
    │   ├── install_converter.py ③ 装 openvino2onnx==1.0.4
    │   └── patch_mapping.py    ④ 补 onnx/mapping.py 转发到 _mapping
    ├── convert/                【转换】
    │   └── ir_to_onnx.py       openvino2onnx 0526.xml → 0526.onnx
    ├── verify/                 【验证】
    │   ├── inspect.py          诊断：opset / 算子 / 输入输出
    │   └── check_spec.py       验收：shape 对照阶段 1 规格表
    └── compat/                 【OpenCV 4.5.4 兼容清洗】
        ├── remove_resize_axes.py ① 删 Resize 的 axes 属性
        ├── eliminate_identity.py ② 消除 Identity 节点
        ├── fold_constants.py     ③ 常量折叠
        ├── downgrade_opset.py    ④ opset 19→13 / ir 9→7 + checker + 保存
        └── clean.py              串联以上四步（等价于旧 fix_onnx_for_cv454.py）

运行（在容器 model/ 目录内）：
    python3 IR_to_ONNX/main.py --print     # 先打印全部命令核对
    python3 IR_to_ONNX/main.py all         # 顺序执行全部阶段
    python3 IR_to_ONNX/main.py verify      # 只做转换后诊断/验收
"""

import sys
from config import ONNX_RAW, ONNX_CLEAN, show_help
from env_setup import mount_drive, install_pip, install_converter, patch_mapping
from env_setup._shell import run
from convert import ir_to_onnx
from verify import inspect, check_spec
from compat import clean


def stage_setup(dry_run=False):
    """阶段一：把环境和文件准备好（幂等：已就位/已安装的步骤自动跳过）。"""
    log.info("[env_setup] ① 确认模型文件就位")
    if dry_run:
        for cmd in mount_drive.commands():
            log.info("   $ %s" % (cmd))
    else:
        ok, msg = mount_drive.ensure_ready()
        log.info("   -> %s" % (msg))
        if not ok:
            log.info("   [WARN] 文件未就位，后续 convert 阶段可能失败")

    log.info("[env_setup] ② 安装 pip")
    if dry_run:
        for cmd in install_pip.commands():
            log.info("   $ %s" % (cmd))
    elif install_pip.is_installed():
        log.info("   -> pip 已安装，跳过")
    else:
        for cmd in install_pip.commands():
            log.info("   $ %s" % (cmd))
            run(cmd)

    log.info("[env_setup] ③ 安装转换工具")
    if dry_run:
        for cmd in install_converter.commands():
            log.info("   $ %s" % (cmd))
    elif install_converter.is_installed():
        log.info("   -> openvino2onnx 已安装，跳过")
    else:
        for cmd in install_converter.commands():
            log.info("   $ %s" % (cmd))
            run(cmd)

    log.info("[env_setup] ④ 打 mapping 补丁")
    log.info("   $ %s" % (patch_mapping.command()))
    if not dry_run:
        log.info("   -> %s" % (patch_mapping.patch()))


def stage_convert(dry_run=False):
    """阶段二：IR → ONNX。"""
    log.info("[convert] %s" % (ir_to_onnx.command()))
    if not dry_run:
        ir_to_onnx.convert()


def stage_verify(dry_run=False):
    """阶段三：诊断 + 规格验收（只读，不改模型）。"""
    if dry_run:
        log.info("[verify] inspect: %s %s %s" % (ONNX_RAW, "/ check_spec:", ONNX_RAW))
        return
    inspect.inspect(ONNX_RAW)
    check_spec.check(ONNX_RAW)


def stage_compat(dry_run=False):
    """阶段四：清洗成 OpenCV 4.5.4 能读的版本。"""
    log.info("[compat] %s %s %s" % (ONNX_RAW, "->", ONNX_CLEAN))
    if dry_run:
        log.info("   $ python3 compat/clean.py")
        return
    clean.clean(ONNX_RAW, ONNX_CLEAN)


def main():
    if len(sys.argv) < 2:
        show_help()
        return

    arg = sys.argv[1]
    if arg == "--print":
        stage_setup(dry_run=True)
        stage_convert(dry_run=True)
        stage_verify(dry_run=True)
        stage_compat(dry_run=True)
        return

    stages = {
        "all": [stage_setup, stage_convert, stage_verify, stage_compat],
        "setup": [stage_setup],
        "convert": [stage_convert],
        "verify": [stage_verify],
        "compat": [stage_compat],
        "patch": [lambda: print("   ->", patch_mapping.patch())],
        "inspect": [lambda: inspect.inspect(ONNX_RAW)],
        "spec": [lambda: check_spec.check(ONNX_RAW)],
        "clean": [lambda: clean.clean(ONNX_RAW, ONNX_CLEAN)],
    }
    if arg not in stages:
        show_help()
        return
    for fn in stages[arg]:
        fn()


if __name__ == "__main__":
    main()
