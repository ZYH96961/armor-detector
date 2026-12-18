# 滤波插件系统（filters/）

一个**可配置、可扩展**的数据滤波工具箱。封装了卡尔曼滤波、滑动平均、一阶低通、EMA 四种方法，用 `config.json` 决定调用哪些插件、以什么顺序、用什么参数，**业务代码零改动**。

零第三方依赖（纯 Python 标准库），可在 Windows / WSL 直接运行。

---

## 1. 目录结构

```
filters/
├── base.py              # 滤波基类 Filter + 注册表（register/get_filter/list_filters）
├── config.json          # ★ 配置：决定插件是否调用、顺序、参数
├── run.py               # 统一入口（CLI）：读配置→加载插件→串联滤波→输出 CSV
├── visualize.py         # 生成滤波前后对比 SVG + 报告
├── plugins/             # 插件目录（自动发现）
│   ├── __init__.py      #   自动导入所有插件并注册
│   ├── kalman.py        #   一维卡尔曼滤波
│   ├── moving_average.py#   滑动平均
│   ├── lowpass.py       #   一阶 RC 低通
│   └── ema.py           #   指数移动平均
└── output/              # 运行结果
    ├── frame_pose_filtered.csv   # 滤波后数据（原列 + *_filtered 列）
    ├── comparison_pitch_deg.svg  # 俯仰角前后对比图
    ├── comparison_yaw_deg.svg    # 偏航角前后对比图
    └── comparison_report.md      # 噪声抑制指标
```

## 2. 怎么用

```bash
cd filters

# 查看所有可用插件
python run.py --list

# 按 config.json 对真实数据滤波（pitch/yaw 走卡尔曼）
python run.py --input ../armor_detector/frame_pose.csv --output output/frame_pose_filtered.csv

# 生成前后对比图和报告
python visualize.py

# 用内置合成数据演示四种滤波（无需外部文件）
python run.py --demo

# 换一套配置
python run.py --input xxx.csv --output yyy.csv --config my_config.json
```

**Python 代码里直接调用**（在线逐帧）：

```python
from base import get_filter
f = get_filter("kalman", q=0.01, r=0.08)   # 从注册表按名字创建
for frame in stream:
    filtered = f.filter(frame.value, dt=0.023)   # 单步递推
```

## 3. 如何用 JSON 决定插件调用

`config.json` 的核心结构：

```json
{
  "default_dt": 0.0229,
  "fields": [
    {
      "name": "pitch_deg",
      "pipeline": [
        {"plugin": "kalman", "enabled": true, "order": 1,
         "params": {"q": 0.01, "r": 0.08}}
      ]
    }
  ]
}
```

- **`enabled: true/false`** —— 决定这个插件是否被调用（这是"用 JSON 决定是否调用"的关键）
- **`order`** —— 多个插件串联时的执行顺序（数字小先执行）
- **`params`** —— 传给插件的参数，直接映射到插件的 `params` 声明
- **`fields[].name`** —— 要对 CSV 的哪一列滤波；输出自动追加 `<name>_filtered` 列

**扩展新插件**：在 `plugins/` 放一个 `.py`，继承 `Filter`、实现 `filter()`、用 `@register` 装饰，然后在 config 里用 `name` 引用。`run.py` 完全不用改——`plugins/__init__.py` 会自动发现并注册。

---

## 4. 滤波原理与选择理由

### 4.1 四种方法原理

| 方法 | 递推公式 | 核心思想 |
|---|---|---|
| **滑动平均 SMA** | yₜ = (xₜ+…+xₜ₋ₙ₊₁)/N | 窗口内等权平均，抹平随机波动 |
| **EMA** | yₜ = α·xₜ + (1−α)·yₜ₋₁ | 指数加权，近的样本权重大，O(1) 递推 |
| **一阶低通** | α = dt/(RC+dt)；yₜ = yₜ₋₁ + α(xₜ−yₜ₋₁) | RC 电路离散化，按时间常数滤高频 |
| **卡尔曼** | 预测 P⁻=P+Q；更新 K=P⁻/(P⁻+R)，x̂=x̂+K(z−x̂) | 概率框架下自适应融合预测与观测 |

### 4.2 为什么本项目选卡尔曼作为默认

数据对象（`frame_pose.csv`）是**云台姿态角**，来源是 PnP 解算——它的噪声有两个特点：

1. **噪声水平会变**：目标远/遮挡/角点模糊时 PnP 误差大，近且清晰时误差小。
   - EMA/SMA 的权重是**固定**的，噪声大时滤不干净、噪声小时又滞后。
   - 卡尔曼的增益 K 是**自适应**的：观测噪声 R 大时自动更信预测（K 变小），目标机动时更信观测（K 变大）。

2. **下游是控制/预测**：自瞄系统要用角度算提前量。卡尔曼有明确的概率解释和状态估计，是跟踪预测的标准方法；未来要升级成"带速度模型预测目标位置"时，可以直接扩展现有框架。

**为什么保留其它三种**：
- **EMA**：最轻量，O(1) 内存，适合算力受限的嵌入式端（如 STM32/K230）快速平滑
- **滑动平均**：最直观，适合离线分析、数据本身围绕均值波动的场景
- **低通**：参数有物理意义（时间常数），需要"不同帧率下手感一致"时用它

### 4.3 参数含义

| 插件 | 参数 | 含义 | 调参方向 |
|---|---|---|---|
| kalman | q | 过程噪声：假设真实值变化多剧烈 | 越大越跟手，越小越平滑 |
| kalman | r | 观测噪声：假设检测有多不准 | 越大越平滑，越小越跟手 |
| ema | alpha | 新样本权重 | 越大越跟手 |
| moving_average | window | 窗口长度 | 越大越平滑、滞后越大 |
| lowpass | rc | 时间常数（秒） | 越大越平滑、与帧率解耦 |

---

## 5. 对检测/预测效果的提升（实测）

用真实数据 `armor_detector/frame_pose.csv`（6180 帧），配置 pitch/yaw 走卡尔曼（q=0.01, r=0.08）。

**抖动指标** = 相邻帧差值的标准差（衡量帧间跳变，比整体方差更能反映噪声）：

| 字段 | 原始抖动 σ | 滤波后 σ | 降低 |
|---|---|---|---|
| pitch_deg（俯仰角） | 0.0312° | 0.0154° | **50.8%** |
| yaw_deg（偏航角） | 1.1922° | 0.2786° | **76.6%** |

**具体提升**：

1. **抑制角点抖动导致的角度跳变**：PnP 对角点像素坐标敏感，装甲板角点哪怕抖 1px，解出的角度就会跳。滤波后 yaw 帧间抖动降 76.6%，画面/控制不再"抽搐"。

2. **保留真实运动趋势**：对比图里蓝线（滤波）紧贴灰线（原始）的中线，说明真实转向被保留，只滤掉了高频毛刺——这是理想滤波的标志，不是"一刀切变直线"。

3. **改善下游预测**：自瞄要预测目标未来位置，输入的角度越稳，预测越准。抖动降低直接减少提前量的误差累积。

4. **实时性不受影响**：卡尔曼单步 O(1)，6180 帧全量滤波瞬时完成，可嵌入 10~30Hz 的在线流水线。

**对比图**：`output/comparison_pitch_deg.svg` / `comparison_yaw_deg.svg`——取抖动最剧烈的 120 帧局部放大，灰色为原始、蓝色为滤波，肉眼可见毛刺被抑制。

---

## 6. 设计说明

- **插件化**：新增滤波算法不改主程序，符合开闭原则
- **配置驱动**：启用/禁用/顺序/参数全在 JSON，便于 A/B 对比不同滤波方案
- **流式接口**：统一 `filter(value, dt)` 单步递推，在线实时与离线批处理共用一套实现
- **状态可重置**：每个插件有 `reset()`，换目标/换场景时清空历史状态，避免污染
- **缺失值容错**：序列中的 `None` 透传且不更新状态，适配检测丢帧
