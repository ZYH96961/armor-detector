# 阶段 6：Foxglove 可视化与实时调参（模块化版）

按功能树拆分，风格与 `PnP_solving/`、`Coordinate_transform_and_TF/` 一致：
每个节点一个 `.py`，docstring 写清"做什么/为什么/输入输出"，全部绝对导入。

**核心思路**：本地（无 ROS2）用 `main.py` 把阶段 4/5 结果组装成可视化场景
（`vision_scene.json` + 叠加图 + Marker JSON）；容器（有 ROS2 humble）里跑
`vision_publisher.py` 发布图像/角点/重投影/TF/目标位姿，Foxglove 经
`foxglove_bridge` 订阅显示，并用 `ros2 param set` 实时调参。两端以 JSON 为公共契约。

## 功能树

```
main.py                          根：离线数据准备 + 总入口 + CLI
├── config.py                    默认参数 / 路径回退 / YAML·CSV / CLI / 话题名
├── scene/                       【场景层：多阶段结果按帧对齐】
│   ├── load.py                  ① 读 pnp_results / target_base / corners / 视频帧
│   └── assemble.py              ② 用 K/D+rvec/tvec 重投影 → Scene（同帧五要素对齐）
├── overlay/                      【图像叠加】
│   └── draw.py                  ③ 绿框(检测)/红框(重投影)/黄误差线/距离文字
├── markers/                      【Marker 构造】
│   └── build.py                 ④ Scene → Marker/MarkerArray 纯 dict（不依赖 rclpy）
├── tuning/                       【实时调参】
│   ├── params.py                ⑤ 参数定义/范围校验/ROS2 声明元数据
│   └── recompute.py             ⑥ 参数变化后重检测+PnP+EMA 平滑（复用阶段2/4）
├── output/                       【输出】
│   └── export.py                ⑦ 导出 scene/叠加图/Marker JSON + 验收打印
├── ros2_node/                    【ROS2（容器里跑）】
│   ├── vision_publisher.py      ⑧ 发布五要素话题 + 参数回调 + 静态/动态 TF
│   └── start_foxglove.sh        ⑨ 一键启动 bridge/node/URDF
├── foxglove/
│   └── layout.json              ⑩ Foxglove 面板布局（3D/Image/Parameters）
└── selftest.py                  ⑪ 无依赖自检（参数/场景/Marker/平滑）
```

## 一、离线跑（无 ROS2 也能跑）

> **cwd 提醒**：模块在哪一级，就在哪一级执行，不要多 `cd` 一层。
> - 本地源码布局：`cd armor_detector`（模块在这个目录下）
> - WSL 容器布局：已经在 `~/official_data/model/`（模块直接在这个目录下），
>   **不要再 `cd armor_detector`**（容器里没这个子目录，会报 `No such file or directory`）。

```bash
# 本地：cd armor_detector ；容器：已在 model/ 即可，不用 cd
python3 Foxglove_visualization_and_tuning/main.py --selftest
python3 Foxglove_visualization_and_tuning/main.py \
    --video ../official_data/data/original_video.mp4 \
    --corners-csv PnP_solving/corners_example.csv
# 容器里角点 CSV 在 PnP_solving/ 子目录下，传 PnP_solving/corners_example.csv
```

产出：

| 文件 | 内容 |
|---|---|
| `vision_scene.json` | 各帧场景：image_wh + targets[角点/重投影/误差/距离/pos_base/四元数] |
| `vision_scene/frame_XXXX.jpg` | 叠加图：绿=检测、红=重投影、黄=误差连线 |
| `vision_markers.json` | 每帧的 Marker dict（无 ROS2 也能看结构是否正确） |

验收打印"同帧五要素对齐 OK"，即每帧每个目标都有 4 检测角点 + 4 重投影点 + base 位姿。

## 二、ROS2 容器里发布（真实 Foxglove 验收）

前置：把整个 `Foxglove_visualization_and_tuning/` 同步进容器 `model/`，
并在容器里重跑一次 `main.py` 生成 `vision_scene.json`（见"同步"小节）。

```bash
source /opt/ros/humble/setup.bash
cd /home/zyh/official_data/model

# 一键启动（含 URDF 示意模型；传 nomodel 可关闭）
# 脚本会自动探测视频/内参/onnx/URDF 路径（容器内外目录层级不同也能找到），
# 启动时打印每项实际路径，找不到会标注但不阻断发布。
bash Foxglove_visualization_and_tuning/ros2_node/start_foxglove.sh

# 另开终端核对话题
ros2 topic list | grep vision          # 应见 corners/reprojection/errors/targets/image_overlay
ros2 topic echo /vision/targets --once # 应见 base_link 下的目标 Marker
ros2 run tf2_tools view_frames         # 生成带时间戳的 frames_*.pdf，确认三段链
```

Foxglove Studio 连接 `ws://localhost:8765`，导入 `foxglove/layout.json`：
- **3D 面板**：看 `base_link → camera_link → camera_optical_frame` TF 树 + 蓝色目标箭头；
- **Image 面板**：订阅 `/vision/image_overlay` 看绿红框是否重合；
- **Parameters 面板**：选 `/exam_vision`，能看到并改所有参数。

> 若未装 `foxglove_bridge`（容器默认没有），脚本会提示安装：
> `sudo apt install ros-$ROS_DISTRO-foxglove-bridge`。不装也能用 `ros2 topic echo`
> 验证五要素话题都在发布，可视化部分等价验收。

## 三、实时调参（验收点）

节点用 ROS2 原生参数，改值即时生效；`conf_th/iou_th/sat_min/color_resp_min/pnp_method`
变化会触发对当前帧**重新检测+PnP+平滑**，画面随即更新：

```bash
ros2 param list /exam_vision
ros2 param set /exam_vision conf_th 0.7         # 抬高置信度 → 弱目标消失
ros2 param set /exam_vision iou_th 0.3          # 调 NMS
ros2 param set /exam_vision pnp_method undistort# 切 PnP 方法 → 重投影点变化
ros2 param set /exam_vision smooth_alpha 0.3    # 目标位姿平滑（EMA）
ros2 param get /exam_vision conf_th
```

参数越界会被 `tuning/params.py` 裁剪并打印警告，不会崩溃。`ros2 param set` 时
节点日志会打印"参数更新: ... → 将重算"，随后"已按新参数重算帧 X：N 目标"。

## 四、URDF 示意模型（可选）

`official_data/urdf/exam_gimbal.urdf` 是教学示意外形（尺寸不代表实车），
保留 `base_link → camera_link → camera_optical_frame` 链，默认外参与
`camera_extrinsics.yaml` 一致。`start_foxglove.sh` 默认用 `robot_state_publisher`
发布 `/robot_description` 与两段静态 TF；传 `nomodel` 则跳过。
外参唯一来源是 YAML（改外参只需改 YAML + 重跑阶段5/6），URDF 只是外观。

## 五、验收清单（阶段 7 第 8、9 条）

- [x] `main.py --selftest` PASS（参数/场景/Marker/平滑）—— 本地实测
- [x] 离线 `main.py` 产出叠加图，绿红框重合、误差线极短 —— 本地实测 6 帧 9 目标对齐 OK
- [x] 容器内 `ros2 topic list` 见 5 类 vision 话题 + `/tf_static` —— 容器实测
- [x] `tf2_echo` / `frames_*.pdf` 确认三段 TF 链（承接阶段5）—— 阶段5 已验收
- [ ] Foxglove 同屏：图像 + 角点 + 重投影 + TF 树 + 目标 3D 位姿一致（需装 `foxglove_bridge`）
- [x] `ros2 param set /exam_vision conf_th 0.7` 后节点日志显示重算、画面更新 —— 容器实测重算 2 目标

## 六、踩坑说明（承接阶段 4/5）

1. **重检测 0 目标的坑（容器实测）**：容器里没有单体 `detector_py.py`，实时调参的
   重检测走模块化目录回退。若用 `import main` 会命中阶段6自己的 `main.py`（没有
   `detect`），且阶段2 `main.py` 的 `from config import CONF_TH` 会命中本模块的
   `config.py`——两处同名冲突导致异常被吞、静默返回 0 目标。修复：`tuning/recompute.py`
   用 `importlib.util.spec_from_file_location` 按**文件路径**加载阶段2 main，加载期间
   摘掉 `config` 缓存并临时把 mod_dir 插入 `sys.path`，结束后恢复（本地模拟容器实测
   重算出 2 目标、dist/pos 与阶段4/5一致）。
2. **参数回调签名（容器实测）**：rclpy `add_on_set_parameters_callback` 的回调参数
   本身就是 `List[Parameter]`，不是带 `.parameters` 的对象，遍历要用 `for p in parameters`。
3. **两条输入路线**：有 onnx 时实时调参真正重检测；没有时参数只更新数值、
   画面用离线 scene（日志会打印警告），教学演示仍可看清参数机制。
4. **四元数 xyzw**：ROS/tf2 用 `[x,y,z,w]`，`markers/build.py` 与阶段5一致。
5. **foxglove_bridge 满屏 `Failed to create service client ... rcl_interfaces` ERROR（容器实测，无害）**：
   这是 ROS 2 已知 bug（ros2/rosidl_typesupport#122）——`rosidl_typesupport_cpp` 库没有为
   service 生成 `get_service_type_support_handle` 符号，bridge 在 humble 上发现不了节点的
   参数服务。**只影响 Foxglove 自带的 Parameters 面板**，不影响话题（图像/角点/重投影/
   Marker/TF 照常 advertise 和显示）。本任务调参用 `ros2 param set` 终端命令，不依赖该面板，
   故验收不受影响。Foxglove 里用 3D + Image 面板即可，参数面板可无视。
6. **TF 不在本节点重复发静态段**：静态 TF 由 `tf_static.json` 发一次（latched），
   动态目标 TF 由 `target_tf.json` 周期性发，避免与阶段5节点双发布冲突——
   二选一运行即可（本脚本只启本节点，不再单独启阶段5的发布节点）。
