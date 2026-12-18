# 阶段 4：PnP 解算 + 重投影验证（模块化版）

按功能树拆成模块文件，风格与阶段 2 `Processing_and_converting_image_information/`、
阶段 3 `Synchronizing_video_and_serial_data/` 一致：每个节点一个 `.py`，
每个文件 docstring 写清"做什么 / 为什么 / 输入输出"，本 README 是教学版说明书。
单体脚本 `../pnp_solver.py` 保留作对照；两版输出逐字节一致。

## 功能树

```
main.py                          根：流程总控 + CLI + 逐目标解算串联
├── config.py                    全局参数 / 路径探测 / YAML / 命令行解析
├── calibration/                 【标定参数】
│   ├── intrinsics.py            ① 读 K/D + 分辨率换算（坑 1）
│   └── armor_size.py            ② 读装甲尺寸 + 类别→尺寸映射
├── object_points/               【物点】
│   └── build.py                 ③ 构造 3D 物点（坑 2：顺序对应角点）
├── solve/                       【解算】
│   └── pnp.py                   ④ solvePnP（full / undistort 两法）
├── reprojection/                【重投影】
│   └── project.py               ⑤ projectPoints + 逐点误差
├── corner_source/               【角点来源】
│   ├── detect_adapter.py        ⑥ 找阶段 2 的 detect()（单体/模块化兼容）
│   ├── from_video.py            ⑦ 视频逐帧检测拿角点
│   └── from_csv.py              ⑧ 离线角点 CSV
├── output/                      【输出】
│   ├── overlay.py               ⑨ 绿=检测 / 红=重投影 叠图
│   ├── export.py                ⑩ 结果 CSV
│   └── report.py                ⑪ 验收打印
└── selftest.py                  ⑫ 合成位姿自检（不需模型/视频）
```

## 运行（在 armor_detector/ 目录）

```bash
# 自检：合成已知位姿，验证解算链路本身（不需模型/视频）
python3 PnP_solving/main.py --selftest

# 输入 A：视频 → 检测 → PnP → 重投影 → 叠图
python3 PnP_solving/main.py 0526.onnx ../data/original_video.mp4 \
    --frames 0,60,120,180,240,300 --outdir pnp_shots_mod --out pnp_results_mod.csv

# 输入 B：离线角点 CSV（无 onnx 时验证算法）
#   目录里自带 corners_example.csv（从真实检测抽的 9 条角点），可直接跑：
python3 PnP_solving/main.py --corners corners_example.csv --outdir ""
#   即使你在 model/ 根目录敲裸文件名、文件其实在 PnP_solving/ 里，也能自动找到
#   （main.py 的 resolve_input() 会在当前目录找不到时回退到脚本目录）。
#   自己准备角点 CSV 时，表头须为 frame,cls,color,x0,y0,x1,y1,x2,y2,x3,y3
```

输出 `pnp_results.csv`（rvec/tvec/距离/误差）与 `pnp_shots/frame_XXXX.jpg`。

> **WSL 实测踩坑（已修复）**：容器 `model/` 下没有单体 `detector_py.py`，
> 检测走模块化目录回退。因 PnP_solving 自己也有一份 `config.py`，阶段 2 的
> `main.py` 里 `from config import CONF_TH` 会误命中它的缓存，报 ImportError。
> `detect_adapter.py` 现已在加载阶段 2 前临时摘掉 `config` 缓存、加载后恢复，
> 回退分支已实测跑通（结果与单体版一致）。**改完需把整个 PnP_solving/ 重新
> 同步进容器 model/ 再跑。**

## 逐模块说明

| 模块 | 做什么 | 为什么单独拆 |
|---|---|---|
| `config.py` | 默认值、config 目录自动探测、YAML 读取、CLI | 调参只改一处；WSL/Windows 两种布局都能找到 config |
| `calibration/intrinsics.py` | 读 K/D，按 `scale`/`crop`/`raw` 换算分辨率 | 内参 1440×1080 vs 视频 1624×1240，不换算整体错位 |
| `calibration/armor_size.py` | 读装甲宽高，类别→尺寸映射 | PnP 物点边长来自物理尺寸，读错距离差 1000 倍 |
| `object_points/build.py` | 按 `tl_bl_br_tr` 构造物点，`literal` 为反例 | 物点顺序必须与检测角点一一对应，否则姿态绕光轴错 180° |
| `solve/pnp.py` | `solvePnP` 两条路（带畸变 / 先去畸变） | 两种解法独立封装，便于切换对比 |
| `reprojection/project.py` | `projectPoints` + 逐点像素误差 | 验收指标集中计算，不混进解算 |
| `corner_source/detect_adapter.py` | 统一阶段 2 两套 detect 的返回格式 | PnP 复用阶段 2 检测，不重复造轮子 |
| `corner_source/from_video.py` | 视频逐帧检测，产出角点 | 角点来源与解算解耦，换来源不动解算 |
| `corner_source/from_csv.py` | 离线角点 CSV | 无模型也能验证算法与课堂演示 |
| `output/overlay.py` | 绿/红四边形叠图 | 肉眼看红绿框是否重合法 |
| `output/export.py` | 固定列写 CSV | 阶段 5 直接读 dist/rvec/tvec |
| `output/report.py` | PASS/需检查 判定 | 验收结论集中一处 |
| `selftest.py` | 合成位姿自检 | 跑真实数据前的第一道分水岭 |

## 导入风格（重要）

全部用**绝对导入**，统一 `from config import ...`、`from calibration.intrinsics import ...`。
`main.py` 开头把本目录插入 `sys.path`。这是阶段 2/3 踩过的坑：
相对导入 `..config` 在 `python3 目录/main.py` 启动方式下会 `attempted relative import
beyond top-level package`，绝对导入可避免。

## 与单体版一致性（实测 2026-12-17）

- `compileall` 通过；`--selftest` 两版都 PASS；
- 真实视频抽 12 帧 17 目标：`pnp_results.csv` 与 `pnp_results_mod.csv`
  **逐字节完全一致**，叠图 `frame_0000/0120/0660.jpg` 的 MD5 也完全一致；
- 验收指标：重投影 mean 0.70 px / max 1.24 px，dist 3.49~7.85 m，17/17 合格。

## 两个坑 + 一个重要概念（与单体版 README 相同）

1. **内参分辨率**：标定 1440×1080 vs 视频 1624×1240，默认 `scale`；
   另备 `crop`（只平移主点）与 `raw`（不换算）。
2. **物点顺序**：必须同检测角点"左上→左下→右下→右上"。yaml 枚举顺序是
   右上起逆时针，`--obj-order literal` 是照抄反例。
3. **重投影误差小 ≠ 绝对距离对**：同一 K 下焦距放大 1.13 倍，tvec 同步放大，
   投影点不动。反例实测：raw 内参 dist 3.20 m（比正确值 3.66 m 差 13%），
   literal 物点 dist 2.63 m，但误差都 <2 px 看着"合格"。
