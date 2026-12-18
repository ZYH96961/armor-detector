#!/bin/bash
# 在 ROS2 容器里执行：bash publish_tf.sh
# ★ 保持本终端运行（Ctrl+C 退出）；另开终端执行下面的 tf2_echo 核对。
# 静态 TF 用 StaticTransformBroadcaster 发布（transient_local 锁存），
# 不要用 `ros2 topic pub -1 /tf_static`：它是 volatile 且发完即退，tf2 收不到。
source /opt/ros/humble/setup.bash 2>/dev/null || source /opt/ros/jazzy/setup.bash 2>/dev/null || true
HERE="$(cd "$(dirname "$0")" && pwd)"
NODE="$HERE/Coordinate_transform_and_TF/ros2_node/static_tf_publisher.py"
TF="$HERE/ft.json"
TARGET="$HERE/ftt.json"
if [ ! -f "$NODE" ]; then echo "找不到节点 $NODE —— 请把整个 Coordinate_transform_and_TF/ 同步进容器"; exit 1; fi
if [ -f "$TARGET" ]; then python3 "$NODE" "$TF" "$TARGET"
else python3 "$NODE" "$TF"; fi

# 另开终端核对：
#   ros2 run tf2_ros tf2_echo base_link camera_link
#   ros2 run tf2_ros tf2_echo camera_link camera_optical_frame
#   ros2 run tf2_tools view_frames   # 生成 frames.pdf 看整棵树
