# 统一日志系统（所有阶段共用）

## 解决什么问题

阶段 2~6 原先大量用 `print` 把"每帧 X 目标""旋转往返误差""匹配帧样本"等运行细节
全打到控制台，真正要紧的验收结论（PASS/FAIL）反而被淹没。现在按重要度分流：

| 级别 | 控制台 | 日志文件 | 用途 |
|---|---|---|---|
| `log.important()` | ✅ 显示 | ✅ 记录 | **影响程序正常运行/验收结论**：PASS/FAIL、错误、警告、输出产物路径、用法提示 |
| `log.warning()` | ✅ 显示 | ✅ 记录 | 警告（可能影响结果） |
| `log.error()` | ✅ 显示 | ✅ 记录 | 错误 |
| `log.info()` | ❌ 不显示 | ✅ 记录 | **运行细节**：每帧处理、自检分项、参数、进度、统计 |

控制台现在只剩：标题、验收结论、输出路径、错误/警告。细节全部进日志，可按模块查。

## 日志文件结构（三级分类，方便分模块定位）

```
armor_detector/logs/
├── 阶段2_检测/
│   ├── main.log          ← 检测主流程
│   └── config.log        ← 配置/帮助
├── 阶段3_同步/
│   └── main.log          ← 视频/串口同步
├── 阶段4_PnP/
│   ├── main.log          ← 总控
│   ├── selftest.log
│   ├── corner_source/
│   │   └── from_video.log
│   └── output/
│       ├── export.log
│       └── report.log    ← 验收
├── 阶段5_坐标TF/
│   ├── main.log
│   ├── selftest.log
│   ├── tf_tree/
│   │   ├── build.log
│   │   └── static_msg.log
│   └── output/export.log
├── 阶段6_Foxglove/
│   ├── main.log
│   ├── selftest.log
│   ├── output/export.log
│   └── tuning/recompute.log
└── 阶段1_ONNX转换/
    ├── main.log
    ├── config.log
    ├── compat/*.log
    └── verify/*.log
```

模块名里的点号转成子目录：`corner_source.detect_adapter` → `corner_source/detect_adapter.log`。
每条日志含时间、级别、logger 名（阶段.模块），例如：

```
2026-12-18 15:14:04 | IMPORTANT | 阶段4_PnP.selftest | 结论：PASS —— PnP 解算链路正确
2026-12-18 15:14:04 | INFO      | 阶段4_PnP.selftest | 真值距离 5.012983 m，解出 5.012983 m
```

## 各模块怎么用（已改好，新增模块照此写）

```python
from phase_log import get_logger, STAGE_PNP   # 每个阶段目录都有 phase_log.py

log = get_logger(STAGE_PNP, "模块名")          # 模块名带点号会建子目录

log.important("结论：PASS")                     # 上控制台 + 进日志
log.info("帧 %d: %d 目标" % (frame, n))         # 只进日志
```

阶段常量（在 `logging_config.py` 定义，各 `phase_log.py` re-export）：
`STAGE_DETECT` / `STAGE_SYNC` / `STAGE_PNP` / `STAGE_TF` / `STAGE_FOXGLOVE` / `STAGE_IR`

## 如何查日志

- 看某阶段某模块细节：`cat armor_detector/logs/阶段4_PnP/main.log`
- 只看所有验收结论：`grep -r "结论\|PASS\|FAIL" armor_detector/logs/`
- 追某次运行：每条日志带时间戳，文件是追加模式，最新记录在末尾

## 两个实现文件

- `logging_config.py`（顶层）：自定义 IMPORTANT 级别 + 双 handler（控制台/文件）+ `get_logger()`
- 各阶段 `phase_log.py`：把 armor_detector 根加入 sys.path，re-export `get_logger` 和阶段常量，
  保证任意 cwd / 任意启动方式（直接运行、被 importlib 按路径加载）都能导入。

## 覆盖环境

- 本地 Windows：`logs/` 在 `armor_detector/` 下
- WSL 容器：同步 `logging_config.py` + 各阶段 `phase_log.py` 到 `model/`，`logs/` 在 `model/logs/` 下
- 日志根可用环境变量 `ARMOR_LOG_ROOT` 覆盖
- 注意：容器 `model/` 根目录是 root 所有，若日志写不进去，用 `sudo` 运行或改 `ARMOR_LOG_ROOT` 到可写目录
