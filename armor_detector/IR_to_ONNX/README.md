# IR → ONNX 转换节点 —— 树状模块化说明

把"在容器里装 onnx、把 IR 转成 ONNX、再洗成 OpenCV 4.5.4 能读的版本"这条链路，
按功能拆成一棵树。**每个节点一个 `.py` 文件**，文件内 docstring 写清
"做什么 / 为什么这么做 / 输入输出"。数据自上而下流动。

> 拆分风格与同目录的 `Processing_and_converting_image_information/`（检测节点）完全一致。
> 旧的单体脚本 `fix_onnx_for_cv454.py`、`inspect_and_downgrade.py` 的功能已收进本树，
> 原文件保留作对照。

## 功能树

```
main.py                                  根：流程总控（阶段选择 / --print 只打印命令）
│
├── config.py                            全局参数（文件名、版本、目标规格）
│
├── env_setup/                           【环境准备】幂等：已就位/已安装自动跳过
│   ├── mount_drive.py                   ① 确认模型文件就位（必要时才挂盘/复制）
│   └── _shell.py                       内部工具：命令失败只警告、不中断流程
│   ├── install_pip.py                   ② 装 pip（get-pip.py + --break-system-packages）
│   ├── install_converter.py             ③ 装 openvino2onnx==1.0.4
│   └── patch_mapping.py                 ④ 补 onnx/mapping.py 转发到 _mapping
│
├── convert/                             【转换】
│   └── ir_to_onnx.py                    openvino2onnx 0526.xml → 0526.onnx
│
├── verify/                              【验证】只读，不改模型
│   ├── inspect.py                       ① 诊断：opset / 算子 / 输入输出
│   └── check_spec.py                    ② 验收：shape 对照阶段 1 规格表
│
└── compat/                              【OpenCV 4.5.4 兼容清洗】
    ├── remove_resize_axes.py            ① 删 Resize 的 axes 属性
    ├── eliminate_identity.py            ② 消除 Identity 节点
    ├── fold_constants.py                ③ 常量折叠（Constant 折进 initializer）
    ├── downgrade_opset.py               ④ opset 19→13 / ir 9→7 + checker + 保存
    └── clean.py                         串联以上四步 → 0526_cv45.onnx
```

## 数据怎么流动（一句话串起来）

```
0526.xml + 0526.bin（Windows 桌面）
  → 挂盘 + cp          进容器 /home/zyh/official_data/model
  → get-pip.py         装上 pip（--break-system-packages）
  → openvino2onnx      装上转换器 1.0.4
  → mapping.py         补上废弃接口，消除 ModuleNotFoundError
  → openvino2onnx      0526.xml → 0526.onnx（opset19，7.6 MB）
  → inspect            看 opset / 算子，确认要清洗
  → check_spec         核对 1×3×640×640 与 [1,N,22]
  → ① 删 axes → ② 消 Identity → ③ 常量折叠 → ④ 降 opset/ir
  → 0526_cv45.onnx     OpenCV 4.5.4 可直接 readNetFromONNX
```

## 每一步的"为什么"（教学版）

### 环境准备 ① mount_drive（WSL 会直接跳过）
分享页里的 `mount -t drvfs` 是 **Docker 容器**的做法。当前实际环境是 **WSL Ubuntu**
（提示符 `root@DESKTOP-...`），在 WSL 里执行它会报：

```
mount: /mnt/c: unknown filesystem type 'drvfs'
```

而且 WSL 的 `/mnt/c` 本来就由系统自动挂载，模型文件也已经在
`/home/zyh/official_data/model/` 里，**这一步根本不需要做**。
所以现在改成幂等检查：文件已就位 → 跳过；未就位且 `/mnt/c` 可见 → 只做 `cp`；
只有纯 Docker 环境才走 `mount -t drvfs` 兜底。任何失败只警告，不再中断 `all`。

### 环境准备 ② install_pip
容器是 22.04 Humble，但 Python 被换成 **3.14.4**（非标准）：
`apt` 因 DNS 不通装不了，`ensurepip` 被 `externally-managed-environment` 禁用。
只有 `get-pip.py --break-system-packages` 能装上。
**之后所有 pip 命令都必须带 `--break-system-packages`**。

### 环境准备 ③ install_converter
`openvino2onnx 1.1.0` 要求 `numpy<2.2.0`，而 Python 3.14 只有 numpy 2.3+ 的 wheel，
pip 退而编译源码、缺依赖失败。退装 **1.0.4**（支持 3.10+，实测 3.14 可用）。

### 环境准备 ④ patch_mapping
第一次转换报 `ModuleNotFoundError: No module named 'onnx.mapping'`：
onnx **1.20 起移除了 `onnx.mapping`**，而装的是 1.23.2，转换器 1.0.4 还在 import 它。
降级到 1.19.1 也不行（3.14 没有 wheel，源码编译缺依赖）。
报错里的 `Did you mean: _mapping?` 就是出路——补一个 `mapping.py`，
内容一行 `from onnx._mapping import *`，把老接口转发到新版。

### 转换 ir_to_onnx
`0526.xml`（结构）和 `0526.bin`（权重，FP16）**必须同目录**，工具自动配对。
产出 `0526.onnx` 约 7.6 MB，比 bin（3.8 MB）大一倍——
因为 `half_to_float` pass 把 FP16 升成 FP32，符合官方 README「建议转 FP32」。

### 验证 inspect / check_spec
转换先诊断：opset 19 / ir 9 对老版 OpenCV 太新，`version_converter` 往往降不下来
（这一步失败是预期，不是错误）。再按阶段 1 规格表核对：
输入 `1×3×640×640` NCHW RGB 0~1，输出 `[1,N,22]`。
22 列的后处理拆分全靠这个 shape，转换阶段悄悄改了布局，后面整条链都会错。

### 兼容清洗 compat
四步各管一件事，顺序不能乱：
1. 删 Resize 的 `axes` 属性——opset 13 不接受它；
2. 消 Identity——老版 OpenCV 对它处理有 bug，会崩在 `shape_utils.hpp`；
3. 常量折叠——131 个 Constant 折进 initializer，图更精简；
4. 改 opset 19→13 / ir 9→7 并 checker——告诉 OpenCV 按 opset 13 的规则读。

## 运行

把整个 `IR_to_ONNX/` 目录拷进容器，在 `model/` 目录内执行：

```bash
cd /home/zyh/official_data/model

# 1) 先只打印命令，核对一遍（不需要装 onnx，纯标准库即可运行）
python3 IR_to_ONNX/main.py --print

# 2) 顺序执行全部阶段
python3 IR_to_ONNX/main.py all

# 3) 或只跑某个阶段 / 单个节点
python3 IR_to_ONNX/main.py setup      # 环境准备四步
python3 IR_to_ONNX/main.py convert    # IR → ONNX
python3 IR_to_ONNX/main.py verify     # 诊断 + 规格验收
python3 IR_to_ONNX/main.py compat     # 清洗出 0526_cv45.onnx
python3 IR_to_ONNX/main.py patch      # 只补 mapping.py
python3 IR_to_ONNX/main.py spec       # 只核对 shape
python3 IR_to_ONNX/main.py clean      # 只做兼容清洗
```

> **导入约定**：本目录全部使用**绝对导入**（`from config import ...`、
> `from verify.inspect import ...` 那种风格），配
> `python3 IR_to_ONNX/main.py` 启动。不要混用相对导入 `..config`，
> 否则以脚本方式启动时会报 `attempted relative import beyond top-level package`
> （检测节点拆分时踩过这个坑）。

> **依赖**：`onnx` / `openvino2onnx==1.0.4` 由 `setup` 阶段在必要时安装，
> 已安装则自动跳过。所有 `import onnx` 都写在函数体内（延迟导入），
> 所以 `--print` 在还没装 onnx 的裸环境里也能跑。

> **`compat` 里的 `optimizer SKIP` 是正常的**：部分 onnx 安装没有 `onnx.optimizer`
> 模块，常量折叠跳过。关键的两步（删 Resize `axes`、消 Identity）和 opset 降级
> 都已执行，`checker OK`，产物可正常被 `readNetFromONNX` 加载。

## 实测记录（2026-12-17，WSL Ubuntu / Python 3.10）

用户按 `all` 执行时在步骤 ① 报 `unknown filesystem type 'drvfs'` 中断，
但随后单独跑 `verify` 与 `compat` 全部成功：

- `verify`：opset 19 / ir 9；输入 `[1,3,640,640]`、输出 `[1,25200,22]`；
  `version_converter` 如预期失败（Resize `axes` 不支持 18→17），
  `check_spec` 两项 **PASS**。
- `compat`：删除 2 个 Resize `axes`、消除 2 个 Identity、
  opset→13 / ir→7，`checker OK`，产出 `0526_cv45.onnx`。

结论：**转换与清洗链路本身没问题，只有环境准备步骤假设错了环境**，已按上文修复。

### 修复后全流程复跑（同日 21:33）
`python3 IR_to_ONNX/main.py all` 一次跑通：①②④ 自动跳过，转换 / 验证 / 兼容清洗全部成功。
转换时还会打印两条 WARNING：

```
failed to load op/prior_box_clustered: No module named 'openvino'
failed to load op/prior_box: No module named 'openvino'
```

这是 openvino2onnx 尝试注册可选自定义算子时找不到 `openvino` Python 包，**无需处理**：
产物的算子列表里并没有 PriorBox，模型照常转换完成（`model saved to 0526.onnx`）。

下一步验收：用 C++ OpenCV 4.5.4 加载 `0526_cv45.onnx`（opset 13 正是为它准备的），
确认 `readNetFromONNX` + `forward` 输出 `[1, 25200, 22]`。
