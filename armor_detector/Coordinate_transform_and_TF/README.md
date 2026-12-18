# 阶段 5：坐标系转换与 TF 发布（模块化版）

按功能树拆分，风格与 `PnP_solving/` 一致：每个节点一个 `.py`，docstring 写清
"做什么/为什么/输入输出"，全部绝对导入。本容器**没有装 ROS2**，所以本模块
先用纯 Python 把 TF 链算对、导出成 ROS2 `TFMessage` 结构；到 ROS2 容器里用
`ros2_node/static_tf_publisher.py` 真正发布 `/tf_static`，再用 `tf2_echo` 验收。

## 功能树

```
main.py                          根：流程总控 + CLI
├── config.py                    参数 / 路径探测 / YAML & CSV 读取
├── frame_math/                  【数学基元】
│   ├── rotation.py              ① RPY / 旋转向量 / 四元数互转
│   └── transform.py             ② 4x4 齐次变换 make/compose/invert/apply
├── extrinsics/                  【外参】
│   └── load.py                  ③ 读 camera_extrinsics.yaml 两段变换
├── tf_tree/                     【TF 树】
│   ├── build.py                 ④ build base→camera→optical + tf2_echo 风格打印
│   └── static_msg.py            ⑤ 导出 TFMessage JSON + publish_tf.sh
├── target_transform/            【目标位姿】
│   └── to_base.py               ⑥ PnP 相机系位姿 → base_link（可选云台姿态）
├── output/                      【输出】
│   └── export.py                ⑦ target_base.csv + 验收打印
├── ros2_node/                   【ROS2 备用】
│   └── static_tf_publisher.py   ⑧ ROS2 容器里发布 /tf_static 和 /tf
└── selftest.py                  ⑨ 旋转/四元数/光轴/链自检
```

## 运行（在 model/ 或 armor_detector/ 目录）

```bash
python3 Coordinate_transform_and_TF/main.py --selftest          # 数值自检，不需数据
python3 Coordinate_transform_and_TF/main.py                     # 默认固定 TF
python3 Coordinate_transform_and_TF/main.py --use-gimbal-pose   # 可选：叠加串口云台姿态
```

产出（默认在当前目录）：

| 文件 | 内容 |
|---|---|
| `tf_static.json` | 两段静态 TF，`tf2_msgs/TFMessage` 结构（四元数 xyzw） |
| `publish_tf.sh` | ROS2 容器里 `ros2 topic pub /tf_static` 命令 + tf2_echo 核对命令 |
| `target_tf.json` | 目标位姿 TF（parent=base_link, child=armor_<frame>_<armor>） |
| `target_base.csv` | 目标位置 px,py,pz（米）+ 四元数 qx,qy,qz,qw + rpy(deg) |

## 逐模块说明

| 模块 | 做什么 | 为什么单独拆 |
|---|---|---|
| `config.py` | 默认文件、路径回退、YAML/CSV 读取、CLI | 阶段 3/4 踩过路径坑，集中做回退更省心 |
| `frame_math/rotation.py` | rpy/旋转向量/四元数互转 | rpy 顺序、四元数 xyzw vs wxyz 是最常见的两个错源 |
| `frame_math/transform.py` | 4x4 齐次变换复合/求逆/作用点 | TF 链本质是矩阵相乘，统一表达不易写反顺序 |
| `extrinsics/load.py` | 读外参两段变换 | 外参是 TF 树唯一几何来源，与 URDF 注入同源 |
| `tf_tree/build.py` | 拼链 + tf2_echo 风格打印 | 无 ROS2 时也能肉眼核对整棵树 |
| `tf_tree/static_msg.py` | 导出 TFMessage JSON + 发布脚本 | 把"算对"接到"发布"的桥，严格对齐 ROS2 字段顺序 |
| `target_transform/to_base.py` | 目标位姿相机系→base_link | PnP 在光学系，下游要机器人系，必须过外参链 |
| `output/export.py` | 结果 CSV + 验收 | 提供 Foxglove 能直接读的规范字段与快速自检 |
| `ros2_node/static_tf_publisher.py` | ROS2 里发布静态/动态 TF | 离线算一次、线上只加载，避免两边重复实现 |
| `selftest.py` | 5 项数值自检 | 上 ROS2 前先排除旋转约定错误 |

## TF 树与两条关键约定

```
base_link
 └── camera_link              (gimbal2camera: t=[0.0461892,0,-0.0603874], rpy=[0,0.091,0])
      └── camera_optical_frame   (camera2optical: rpy=[-π/2,0,-π/2], t=0)
```

1. **光学旋转必须加**：`camera2optical` 的 `[-π/2,0,-π/2]` 把 ROS 光学系
   （x右/y下/z前）接到相机机械系。漏了它，目标朝向整体错——自检里验证
   "光学 +z(前) → 相机 +x"、"光学 +y(下) → 相机 -z"。
2. **rpy 顺序**：URDF 固定轴 `R = Rz(yaw)·Ry(pitch)·Rx(roll)`。
   `gimbal2camera` 的 `[0,0.091,0]` 是 pitch（绕 y），不是 yaw。

目标转换：`p_base = T_base_optical · tvec`，`R_base_armor = R_base_optical · R_armor_opt`，
其中 `T_base_optical = T_base_cam · T_cam_optical`。四元数按 ROS 顺序 `[x,y,z,w]` 导出。

## 固定 TF vs 云台姿态（默认固定）

题面与 `urdf/README.md` 明确：示意模型固定安装、不随串口姿态转动，考核采用**固定 TF**
约定，所以默认不开云台姿态。`--use-gimbal-pose` 是题面允许的可选项：把串口
roll/pitch/yaw 按 URDF rpy 合成进 `base→camera_link`（绕 base 原点旋转安装姿态，
安装平移保持外参值）。两条路线本地都实测 PASS。

## 实测验收（2026-12-17，纯 Python，无 ROS2）

- 自检 5 项全 PASS（旋转往返误差 ~1e-16、光轴映射正确、正反变换自洽）；
- 固定 TF：17 个目标 base 系距离 3.54~7.90 m（中位 4.95 m），x 前向 3.50~7.83 m，
  相机系/ base 系距离差平均 0.053 m（外参仅 6 cm 平移，符合预期），PASS；
- 云台姿态路线：距离 3.52~7.88 m，差 0.028 m，PASS；
- 装甲板法向在 base 系约 `[-0.56, 0.81, 0.18]`，指向相机方向（-x 分量），朝向合理。

## 到 ROS2 容器发布（验收 tf2_echo）

**关键：不要用 `ros2 topic pub -1 /tf_static`**。`/tf_static` 是锁存话题（transient_local），
`topic pub` 默认 volatile 且 `-1` 发完即退——会卡在 "Waiting for at least 1 matching
subscription(s)"，tf2 收不到，`tf2_echo` 报 "frame does not exist"。必须用
`StaticTransformBroadcaster` 节点持续发布（内部就是 transient_local）。

```bash
source /opt/ros/humble/setup.bash   # 或 jazzy
# 一条命令：脚本会自动找到节点并持续发布（保持此终端运行，Ctrl+C 退出）
bash publish_tf.sh
# 等价的手动写法（注意节点在 Coordinate_transform_and_TF/ 子目录下）：
#   python3 Coordinate_transform_and_TF/ros2_node/static_tf_publisher.py tf_static.json target_tf.json
# 核对（另开一个终端）：
ros2 run tf2_ros tf2_echo base_link camera_link
ros2 run tf2_ros tf2_echo camera_link camera_optical_frame
ros2 run tf2_tools view_frames        # frames.pdf 看整棵树
```

> 本工作容器（Windows 侧）没有 ROS2，`ros2_node/` 只是备用节点，需在装了 ROS2 的
> 容器里运行；发布脚本已自动兼容 humble/jazzy 两种 setup。节点启动后会连续 5 秒
> 每秒重发一次（防止订阅者尚未建好时首帧丢失），之后靠 transient_local 锁存维持，
> 保持进程运行 tf2_echo 即可查到完整链。

## 实测踩坑（2026-12-17 容器实跑）

1. **验收假差异 0.53 m**：离线 `--corners` 生成的 `pnp_results.csv` 里同帧多目标
   `armor` 列全是 0，验收用 `(frame,armor)` 回查相机系距离发生键冲突、取错行。
   已修：每条目标直接携带自己的 `cam_dist`，不再回查；冲突场景实测最大差回到
   0.055 m（外参平移量级）。
2. **`ros2 topic pub -1 /tf_static` 卡住 + tf2_echo 查不到帧**：volatile QoS + 发完即退，
   tf2 收不到。已修：改用 StaticTransformBroadcaster 持续发布。
3. **`can't open file 'ros2_node/static_tf_publisher.py'`**：节点实际在
   `Coordinate_transform_and_TF/ros2_node/` 下，命令少写了前缀；publish_tf.sh 已
   自动用 `$HERE/Coordinate_transform_and_TF/ros2_node/...` 定位。
4. **目标 TF 同名 frame 互相覆盖**：离线 corners CSV 里同帧多目标 `armor` 列全是 0，
   原命名 `armor_<frame>_<armor>` 会重复（如 `armor_0_0` 出现 2 次），TF2 里同名
   frame 覆盖、Foxglove 显示不全。已修：改用全局唯一 slot（enumerate 序号），
   17 目标实测 17 个唯一 frame。
5. **`tf2_echo` 四元数符号相反**：`[0.5,-0.5,0.5,-0.5]` 与离线导出的
   `[-0.5,0.5,-0.5,0.5]` 是同一个旋转（q 与 -q 等价），旋转矩阵逐元素相同，无需处理。
6. **`frames.pdf` 找不到**：新版 `tf2_tools` 生成带时间戳的 `frames_YYYY-MM-DD_HH.MM.SS.pdf`，
   不是固定名；`ls frames_*.pdf` 即可。核对命令必须带 `ros2 run tf2_tools view_frames`
   前缀，直接敲 `view_frames` 会 command not found。
