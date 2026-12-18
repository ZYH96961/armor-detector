# RoboMaster 视觉算法与数据滤波工具集

本仓库包含两个相互独立、可组合使用的模块：

| 模块 | 目录 | 用途 |
|---|---|---|
| **视觉算法流水线** | `armor_detector/` | 从 IR 模型转换 → YOLO 检测 → 视频串口同步 → PnP 解算 → 坐标 TF → Foxglove 可视化与实时调参的完整六阶段链路 |
| **数据滤波插件系统** | `filters/` | 可配置、可扩展的滤波工具箱（卡尔曼 / 滑动平均 / 低通 / EMA），用 JSON 决定插件调用 |

> 分支：`dev/vision-team`。数据文件、日志、图片、编译产物已通过 `.gitignore` 排除，仓库只保留源码与文档。

---

## 一、环境依赖

- Python 3.8+（`filters/` 纯标准库；`armor_detector/` 部分模块需要 `numpy`、`opencv-python`、`onnx`）
- 可选：ROS2 Humble（仅 `Foxglove_visualization_and_tuning/ros2_node/` 的在线节点需要）
- 可选：Foxglove Studio（可视化）

安装示例：
```bash
pip install numpy opencv-python onnx
```

## 二、filters/ —— 数据滤波插件系统

**零第三方依赖**，纯标准库运行。

```bash
cd filters

# 查看所有可用插件
python run.py --list

# 按 config.json 对数据滤波（输出追加 *_filtered 列）
python run.py --input ../armor_detector/frame_pose.csv --output output/frame_pose_filtered.csv

# 生成滤波前后对比图（SVG）与报告
python visualize.py

# 内置合成数据演示四种滤波
python run.py --demo
```

**用 JSON 决定插件调用**：编辑 `filters/config.json`，每个字段的 `pipeline` 中：
- `enabled: true/false` —— 是否调用该插件
- `order` —— 多个插件串联顺序
- `params` —— 插件参数

新增插件：在 `filters/plugins/` 放一个 `.py`，继承 `Filter`、`@register` 装饰即可，主程序无需改动。

详细说明见 [`filters/README.md`](filters/README.md)（含滤波原理、选择理由、实测效果：pitch 抖动降 50.8%、yaw 降 76.6%）。

## 三、armor_detector/ —— 视觉算法六阶段流水线

按阶段组织，每阶段入口为 `main.py`，支持 `--selftest` 自检：

```bash
cd armor_detector

# 各阶段自检（无需 ROS2 / 视频）
python3 PnP_solving/main.py --selftest
python3 Coordinate_transform_and_TF/main.py --selftest
python3 Foxglove_visualization_and_tuning/main.py --selftest

# 阶段4 PnP 离线解算（模型 + 视频）
python3 PnP_solving/main.py <模型.onnx> <视频.mp4> --frames 0,60,120 --out pnp_results.csv

# 启动 ROS2 可视化节点（需 Humble + foxglove_bridge）
bash Foxglove_visualization_and_tuning/ros2_node/start_foxglove.sh
# Foxglove Studio 连 ws://localhost:8765
```

阶段清单：

| 阶段 | 目录 | 功能 |
|---|---|---|
| 1 | `IR_to_ONNX/` | OpenVINO IR → ONNX 转换、opset 降级、兼容清洗 |
| 2 | `Processing_and_converting_image_information/` | YOLO 检测：预处理 → 推理 → 后处理 |
| 3 | `Synchronizing_video_and_serial_data/` | 视频时间戳与串口数据同步 |
| 4 | `PnP_solving/` | 装甲板角点 → PnP 位姿解算 |
| 5 | `Coordinate_transform_and_TF/` | 相机系 → base_link 坐标变换、TF 树 |
| 6 | `Foxglove_visualization_and_tuning/` | 可视化数据组装 + ROS2 节点 + 实时调参 |

说明文档见 [`armor_detector/README.md`](armor_detector/README.md) 与 [`armor_detector/LOGGING.md`](armor_detector/LOGGING.md)（日志分级约定）。

## 四、目录结构

```
.
├── README.md             本文件
├── .gitignore            排除数据/日志/图片/编译产物
├── filters/              滤波插件系统
│   ├── base.py           基类 + 注册表
│   ├── config.json       ★ 插件调用配置
│   ├── run.py            统一入口
│   ├── visualize.py      对比图生成
│   ├── plugins/          四种滤波实现
│   └── output/           对比图与报告（验收产物）
└── armor_detector/       视觉算法六阶段
    ├── IR_to_ONNX/
    ├── Processing_and_converting_image_information/
    ├── Synchronizing_video_and_serial_data/
    ├── PnP_solving/
    ├── Coordinate_transform_and_TF/
    ├── Foxglove_visualization_and_tuning/
    └── logging_config.py  统一日志框架
```

## 五、分支说明

- `main`：主分支
- `dev/vision-team`：视觉组开发分支（当前提交）
