# 阶段 3：视频 / 串口同步与云台姿态（模块化版）

把原来的单体 `sync_serial.py` 按功能树拆开，每个文件只做一件事。
父目录的 `sync_serial.py` 保留为可直接运行的单体参照版；本目录是教学/维护用的模块化版。

## 功能树

```
main.py                       根：流程总控 + 命令行 + 验收打印
├── config.py                 集中配置：路径 / 容差 / 采样帧 / 导出列
├── video_timestamps.py       【读入】timestamps.csv → 每帧真实采集时刻
├── serial_receive.py         【读入】serial_receive.csv → 串口姿态 + 弹速
├── matching.py               【核心】按 bag_timestamp_ns 最近邻匹配
├── pose.py                   【提取】roll/pitch/yaw（deg + rad）、bullet_speed
├── stats.py                  【验收】|dt| 分布统计 + 空档帧定位
└── export.py                 【导出】frame_pose.csv（供阶段4 PnP）
```

## 逐个模块说明

| 模块 | 做什么 | 为什么这么做 | 输入 → 输出 |
|---|---|---|---|
| `config.py` | 集中放数据目录、默认采样帧、验收容差、CSV 列 | 阈值散落各处容易漏改；换数据集只改这里；数据目录自动探测两种布局 | 无 → 常量 |
| `video_timestamps.py` | 读 `timestamps.csv`，返回 `(frame, bag_timestamp_ns)` | 播放时刻被均匀化，不是真实采集时刻；纳秒时间戳必须用 `int`，float64 会丢约 100ns | CSV 路径 → `list[(frame, int ns)]` |
| `serial_receive.py` | 读 `serial_receive.csv`，取姿态与弹速 | 文件带 UTF-8 BOM，须用 `utf-8-sig`；只保留 4 个有用字段，度→弧度留给 pose | CSV 路径 → `(times, records)` |
| `matching.py` | 每帧找时间上最接近的串口记录，算 `dt_ns` | 两个 CSV 都升序，`bisect` 每帧 O(log M)；dt 的绝对值是下游判断姿态可信度的依据 | 帧列表 + 串口 → 匹配结果 |
| `pose.py` | 展开姿态字段，同时给 deg 和 rad | 串口是**度**，TF/URDF 是**弧度**；直接塞度会让云台疯转 | 匹配结果 → 带 rpy/弹速的行 |
| `stats.py` | 统计 mean/p50/p95/max，列出 `>5ms` 的帧 | 验收要全局分布，还要把真实串口空档帧和普通帧分开 | 姿态行 → 统计字典 |
| `export.py` | 写 `frame_pose.csv` | 阶段4 按 frame 关联检测结果和姿态，落盘后不必重跑同步 | 姿态行 → CSV 文件 |
| `main.py` | 串联全流程，解析命令行，打印验收 | 编排集中一处，加新步骤不动功能模块 | 命令行参数 → 终端输出/CSV |

## 运行（在 armor_detector/ 下）

```bash
python3 Synchronizing_video_and_serial_data/main.py \
    --check --out frame_pose.csv
```

数据目录由 `config.resolve_data_dir()` 自动探测，兼容两种布局：

- Windows 工作区：`armor_detector/Synchronizing.../` → `../../official_data/data`
- 容器（实测）：`official_data/model/Synchronizing.../` → `../../data`

自动探测失败时用 `--data-dir /home/zyh/official_data/data` 显式指定。
启动时会打印 `[0] data dir:` 确认路径，找不到文件会直接报错而不是等到 open 才崩。

只看几帧：

```bash
python3 Synchronizing_video_and_serial_data/main.py \
    --samples 0,240,6179
```

全用绝对导入，配 `python3 目录/main.py` 启动；不要混用相对导入
（上次 `modular/` 踩过 `attempted relative import beyond top-level package`）。

## 实测验收（本数据包）

- 6180 帧全部匹配，无漏帧。
- `|dt|`：mean 0.845ms / p50 0.685ms / p95 1.768ms / max 55.419ms。
- 14 帧 `|dt|>5ms`：首帧 9.2ms，以及 frame 6057~6061 附近一段
  **113.8ms 的真实串口空档**。这是数据缺口不是算法错；这些帧姿态是旧值，
  阶段4/5 应按 `dt_ns` 标记。默认验收容差 60ms 即为容纳该空档。
- 抽样：frame 100 → rpy `(0, -17.66°, -0.19°) ≈ (0, -0.3082, -0.0033) rad`，弹速 15.00。
