# 检测节点离线验证（Docker 容器内执行）

## 为什么之前满屏报错

C++ 代码不是 shell 命令。把 `struct Armor {` 这类代码粘进 bash，
bash 会把每一行当成命令去执行，于是 `const: command not found`、
`syntax error near unexpected token '('`。正确流程是：
**保存成 .cpp 文件 → g++ 编译 → 运行生成的可执行文件**。

## 第 1 步：把文件放进容器

用 VSCode 远程连到容器后，把本目录的 `detector.cpp` 拖到容器里
`/home/zyh/official_data/model/` 下。或者在容器终端执行（C 盘已挂载时）：

```bash
cp "/mnt/c/Users/张宇航/Desktop/视觉,小工训/armor_detector/detector.cpp" /home/zyh/official_data/model/
```

## 第 2 步：确认 OpenCV 可用

```bash
pkg-config --modversion opencv4
```

能打印出版本号（如 4.5.4）即可。若报 `No package 'opencv4'`，
说明容器装的是 ROS2 Humble 精简版，先装 OpenCV 开发包：

```bash
apt update && apt install -y libopencv-dev pkg-config
```

## 第 3 步：编译（注意这是一整行）

```bash
g++ /home/zyh/official_data/model/detector.cpp -o /home/zyh/official_data/model/detector $(pkg-config --cflags --libs opencv4)
```

编译成功不会有任何输出，只回到提示符。此时多出一个可执行文件 `detector`。

## 第 4 步：运行

有图形界面（容器内接了 X11/VNC）时：

```bash
cd /home/zyh/official_data/model
./detector 0526.onnx ../data/original_video.mp4
```

无图形界面时把 `cv::imshow` 那两行改成 `cv::imwrite` 存图，
或用 `./detector 0526.onnx 0` 直接读摄像头（需映射 /dev/video0）。

第三个参数是置信度阈值，可调，例如 `./detector 0526.onnx ../data/original_video.mp4 0.3`。

第四个参数可选：每隔多少帧存一张带框的图（验收逐帧核对用），第五个参数是存图目录：

```bash
./detector 0526.onnx ../data/original_video.mp4 0.5 60 shots
```

上面命令会每 60 帧存一张到 `shots/frame_0.jpg`、`shots/frame_60.jpg`…，
用图片查看器逐张看，比实时播放更容易确认角点是否贴合。

## 验收怎么判合格

对照 `阶段 2：YOLO 检测节点.txt` 第 25 行，三条都要满足：

1. **角点贴合**：存图里绿框的四角压在装甲板四个角上，不是偏在旁边、不是只框住灯条一半。
2. **颜色/类别正确**：框上标注 `class/color%`，如 `1/0` 表示 1 号装甲板蓝色，跟画面实际一致。
3. **置信度合理**：真装甲板通常 0.7 以上；若满屏 0.5~0.6 的框或漏检严重，调第三个参数（0.3~0.7 之间试）。

若存图里框整体偏移一个固定方向 → 十有八九是坐标还原漏了减 pad；
若框都压扁/拉长 → letterbox 用了直接 resize 而非等比缩放。

## VSCode 里 `#include` 画红线怎么办

报错 `无法打开源文件 "opencv2/dnn.hpp"` 是 **IntelliSense 的提示，不是编译错误**。
判断标准只有一个：终端里 `g++` 那条命令能否编译成功。能过就忽略红线。

要彻底消除红线，取决于 VSCode 打开文件的方式：

- **远程连容器打开**（推荐）：把本目录的 `.vscode/c_cpp_properties.json`
  也放进容器对应目录，IntelliSense 会自动读取，指向 `/usr/include/opencv4`。
  放好后按 `Ctrl+Shift+P` → `C/C++: Reset IntelliSense Database`。
- **Windows 本地打开**：Windows 侧没装 OpenCV，头文件确实不存在。
  要么在 Windows 装 OpenCV 并配置 `includePath`，要么干脆忽略——
  反正代码最终在容器里编译。

## 终端里该敲什么、不该敲什么

| 内容 | 能否直接粘进 bash |
|---|---|
| `cd /home/...`、`g++ ...`、`./detector ...` | 可以，每次只粘一行 |
| C++ 代码（`struct`、`for`、`std::sort`…） | 不可以，必须先存成 .cpp |
| 说明文字和占位符 `<路径>` | 不可以，粘进去必报错 |

---

## 阶段 3：视频 / 串口同步与云台姿态

脚本：`sync_serial.py`（Python 标准库即可，无第三方依赖）

```bash
python3 sync_serial.py --check --out frame_pose.csv
```

模块化版：`Synchronizing_video_and_serial_data/`（按读入/匹配/姿态/验收/导出拆成
7 个功能文件 + `main.py` 总控，每个文件 docstring 写"做什么/为什么/输入输出"，
目录内 README 有功能树与逐个模块说明）。两版输出逐行一致。

```bash
python3 Synchronizing_video_and_serial_data/main.py --check --out frame_pose.csv
```

原理：取 `timestamps.csv` 每帧的 `bag_timestamp_ns`，到 `serial_receive.csv` 里找
时间戳最近邻的一条记录，取出 roll/pitch/yaw 和 bullet_speed。
**不要用视频播放时刻同步**（播放时刻被均匀化，不是真实采集时刻）。

三个必须注意的点：

1. 纳秒时间戳约 `1.79e18`，超过 float64 精确上限，必须用 `int` 读，转 float 会丢精度。
2. `serial_receive.csv` 有 UTF-8 BOM，用 `encoding='utf-8-sig'`，否则列名读错。
3. 串口里的姿态角是**度**，而 TF / URDF 用**弧度**；`frame_pose.csv` 同时导出 deg 和 rad 两列，阶段 5 直接用 rad 列。

本包实测验收结果：

- 6180 帧全部匹配成功，无漏帧。
- `|dt|` 平均 0.845 ms，中位数 0.685 ms，p95 1.768 ms。
- 14 帧 `|dt|>5ms`：首帧（9.2ms，串口起始时刻差）与 frame 6057~6061 附近一段
  **113.8ms 的真实串口空档**（最大 55.4ms）。这是数据缺口不是算法错；
  这些帧的姿态是旧值，阶段 4/5 使用时应按 `dt_ns` 标记。

---

## 阶段 4：PnP 解算 + 重投影验证

脚本：`pnp_solver.py`（依赖 cv2 + numpy + pyyaml；与阶段 2 共用同一套检测链路）。

**模块化版**：`PnP_solving/`（按标定/物点/解算/重投影/角点来源/输出拆成功能树，
每文件 docstring 写"做什么/为什么/输入输出"，目录内 README 有逐模块说明）。
两版输出逐字节一致（CSV 与叠图 MD5 都相同），推荐用模块化版学习与讲解：

```bash
python3 PnP_solving/main.py --selftest
python3 PnP_solving/main.py 0526.onnx ../data/original_video.mp4 --frames 0,60,120
```

```bash
# 先做自检（合成一个已知位姿，验证解算链路本身对不对，不需要模型/视频）
python3 pnp_solver.py --selftest

# 用检测节点拿角点并解 PnP：隔 60 帧取一帧，绿=检测角点 红=重投影角点
python3 pnp_solver.py 0526.onnx ../data/original_video.mp4 --frames 0,60,120,180,240,300

# 若已有离线角点 CSV，可只验证算法
python3 pnp_solver.py --corners corners.csv --video-wh 1624x1240
```

输出：`pnp_results.csv`（每目标 `rvec/tvec/dist/err_mean/err_max`）与
`pnp_shots/frame_XXXX.jpg`（检测角点绿框 + 重投影角点红框叠加对比）。

### 原理（做什么 / 为什么）

检测只给出"图上的四边形"，不知道目标多远、朝哪。PnP 用已知物理尺寸把像素
换算成米：

1. 物点：装甲板平面 z=0、中心原点，x 向右（灯条连线）、y 向上，
   4 角为 `(±w/2, ±h/2, 0)`；小装甲 `0.135x0.055 m`，大装甲 `0.225x0.055 m`。
2. 2D 点：YOLO 输出 col 0..7，顺序 **左上→左下→右下→右上**（原图坐标）。
3. `cv2.solvePnP(物点, 角点, K, D)` 得到相机系 `rvec/tvec`；
   也可先 `undistortPoints` 再用零畸变求解（`--pnp-method undistort`）。
4. `cv2.projectPoints` 把 3D 点投回图像，与检测角点逐点比像素距离 = 重投影误差。

### 两个必须注意的坑

**坑 1：内参分辨率不一致。** `camera_intrinsics_6mm.yaml` 标定在 **1440x1080**，
而视频是 **1624x1240**。直接拿标定的 K 去投影，主点/焦距错位，误差会到几百像素。
脚本默认 `--intrinsics-mode scale`：fx/cx 乘 `1624/1440`，fy/cy 乘 `1240/1080`。
若你的内参其实是视频的中心裁剪标定，改用 `--intrinsics-mode crop`；
若内参已按视频分辨率给出，用 `raw`。启动时打印的 `有效 K fx/fy/cx/cy` 要核对。

**坑 2：物点顺序不能照抄 yaml。** yaml 里枚举的是
`(+,+)(-,+)(-,-)(+,-)`（右上、左上、左下、右下），只是"列出四点"，不是角点顺序。
检测角点是左上→左下→右下→右上，物点必须同序，默认 `tl_bl_br_tr` 已处理。
`--obj-order literal` 是课堂反例：照抄会解出绕光轴错 180° 的姿态。

### 验收判据

- 重投影点与检测角点基本重合：`err_max <= 5 px`（可用 `--err-limit` 调）；
- 位姿平移为合理米级：`dist` 在 0.1~50 m 之间；
- 控制台末尾打印 PASS/需检查。若误差大，先查内参 mode，再查物点顺序。

> **重要概念（考试常问）**：重投影误差小，只证明"K、畸变、物点、角点四者自洽"，
> **不能**证明绝对距离对。因为只要 PnP 和重投影用同一个 K，K 的焦距放大 1.13 倍
> 会让 tvec 同步放大 1.13 倍，投影点纹丝不动。所以绝对距离必须靠正确的 K
>（本项目即 `scale` 换算到视频分辨率）来保证，最好再用已知距离的真实标靶实测核对。

### 实测验收（2026-12-17，WSL 内 OpenCV 5.1 + 0526.onnx）

自检：`python3 pnp_solver.py --selftest`，两种 PnP 方法都 PASS —— 合成位姿
5.013 m 解出误差 1.7e-7 m，重投影误差 <1e-5 px。

真实视频抽 12 帧（0~660）共 17 个装甲板目标：

| 指标 | 实测 |
|---|---|
| 重投影误差 mean / max | 0.70 px / **1.24 px** |
| 距离范围 | 3.49 ~ 7.85 m（中位 4.90 m） |
| `err_max <= 5px` | **17/17 全部合格** |

**反例实测（讲课时演示，说明上面的"重要概念"）**：同一帧 0 同一目标，
- 正确配置（scale + tl_bl_br_tr）：dist **3.66 m**，err 0.97 px；
- `--intrinsics-mode raw`（K 不换算）：dist **3.20 m**，err 0.89 px —— 误差一样小，
  距离却差 13%（正好是 1624/1440 ≈ 1.128 的换算系数）；
- `--obj-order literal`（物点照抄 yaml）：dist **2.63 m**，err 1.97 px —— 距离错得更多。

结论：重投影误差都"看着合格"，但只有配置正确时距离才可信。`pnp_shots/frame_0000.jpg`
里绿框（检测角点）与红框（重投影角点）几乎完全重合，可逐帧肉眼核对。

---

## 阶段 5：坐标系转换与 TF 发布

模块化版 `Coordinate_transform_and_TF/`（数学基元 / 外参 / TF 树 / 目标位姿 / 输出 /
ROS2 节点六大块，每文件 docstring 教学版，目录内 README 有完整说明）。本容器没装
ROS2，模块先用纯 Python 把 TF 链算对并导出成 ROS2 `TFMessage` 结构，再到 ROS2 容器发布。

```bash
python3 Coordinate_transform_and_TF/main.py --selftest   # 5 项数值自检 PASS
python3 Coordinate_transform_and_TF/main.py              # 固定 TF + 目标转 base_link
```

要点：
- TF 树 `base_link → camera_link → camera_optical_frame`，**光学旋转 `[-π/2,0,-π/2]` 必须加**；
- `gimbal2camera` 的 rpy `[0,0.091,0]` 是 pitch（绕 y，URDF 固定轴 RzRyRx）；
- PnP 位姿在相机光学系，`p_base = T_base_optical · tvec`，四元数按 ROS `[x,y,z,w]`；
- 默认固定 TF（题面/URDF 约定），`--use-gimbal-pose` 可叠加串口云台姿态（可选）。

产物：`tf_static.json` / `publish_tf.sh`（ROS2 发布 + tf2_echo 核对命令）、
`target_base.csv`（目标 base 系位置+四元数）、`target_tf.json`。实测两路线都 PASS：
目标 base 系距离 3.54~7.90 m、x 前向为正、相机/base 距离差仅 5 cm（外参平移量级）。

## 阶段 6：Foxglove 可视化与实时调参

模块化版在 `Foxglove_visualization_and_tuning/`（11 个 .py + 启动脚本 + 布局），
详见该目录 README。本地离线把阶段4/5结果组装成 `vision_scene.json` + 叠加图 +
Marker JSON（`python3 Foxglove_visualization_and_tuning/main.py --selftest` / 带 `--video`）；
容器里 `vision_publisher.py` 发布图像/角点/重投影/TF/目标位姿五要素，Foxglove 经
`foxglove_bridge` 订阅，`ros2 param set /exam_vision conf_th 0.7` 实时调参并重算。

要点：绿框=检测角点、红框=重投影、黄线=误差；角点/重投影在 `camera_optical_frame`，
目标位姿在 `base_link`；角点顺序与物点顺序必须一一对应；`foxglove_bridge` 容器默认未装，
`start_foxglove.sh` 会提示 apt 安装，不装也能用 `ros2 topic echo` 验证话题。
