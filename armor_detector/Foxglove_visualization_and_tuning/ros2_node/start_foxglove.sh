#!/bin/bash
# 阶段6：在 ROS2 容器里启动 Foxglove 可视化 + 实时调参节点。
# 用法：source /opt/ros/humble/setup.bash && bash Foxglove_visualization_and_tuning/ros2_node/start_foxglove.sh
# 说明：脚本用 $HERE 自动定位目录，可在任意 cwd 下执行。

# 不用 set -u：ros 的 setup.bash 在 set -u 下可能因未定义环境变量直接退出
echo "==================================================================="
echo "[阶段6] start_foxglove.sh 已执行  $(date '+%H:%M:%S')"
echo "==================================================================="
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"          # .../ros2_node/
PKG="$(dirname "$HERE")"                                      # .../Foxglove_visualization_and_tuning/
MODEL_DIR="$(dirname "$PKG")"                                 # .../official_data/model/

source /opt/ros/humble/setup.bash 2>/dev/null || source /opt/ros/jazzy/setup.bash 2>/dev/null || true

echo "=== 阶段6 Foxglove 可视化启动 ==="
echo "PKG=$PKG  MODEL_DIR=$MODEL_DIR"

# 路径探测：容器内外目录层级可能差一层（official_data/ 下或再套一层），
# 逐个候选挑第一个存在的，避免写死单一路径导致找不到文件。
pick_path() {
  for p in "$@"; do
    [ -e "$p" ] && { echo "$p"; return 0; }
  done
  echo ""
}

VIDEO=$(pick_path \
  "$MODEL_DIR/../official_data/data/original_video.mp4" \
  "$MODEL_DIR/../data/original_video.mp4" \
  "$MODEL_DIR/data/original_video.mp4")
CONFIG=$(pick_path \
  "$MODEL_DIR/../config" \
  "$MODEL_DIR/../official_data/config" \
  "$MODEL_DIR/config")
SCENE=$(pick_path \
  "$MODEL_DIR/vision_scene.json" \
  "$PKG/vision_scene.json")
MODEL=$(pick_path \
  "$MODEL_DIR/0526.onnx" \
  "$MODEL_DIR/../official_data/model/0526.onnx")
URDF=$(pick_path \
  "$MODEL_DIR/../official_data/urdf/exam_gimbal.urdf" \
  "$MODEL_DIR/../urdf/exam_gimbal.urdf" \
  "$MODEL_DIR/urdf/exam_gimbal.urdf")

echo "  视频:   ${VIDEO:-未找到（图像话题将跳过）}"
echo "  配置:   ${CONFIG:-未找到（重检测将跳过）}"
echo "  场景:   ${SCENE:-未找到}"
echo "  模型:   ${MODEL:-未找到（参数仅更新数值）}"
echo "  URDF:   ${URDF:-未找到}"

# 0) 依赖检查：foxglove_bridge 未装则提示（不影响节点先跑）
if ! ros2 pkg prefix foxglove_bridge >/dev/null 2>&1; then
  echo "[提示] 未检测到 foxglove_bridge。若要在 Foxglove Studio 里看，请先安装："
  echo "        sudo apt update && sudo apt install ros-\$ROS_DISTRO-foxglove-bridge"
  echo "        （装完后重新 source 并再跑本脚本；不装也能用 ros2 topic echo 验证话题）"
fi

# 1) 可选：URDF 示意模型（外参以 camera_extrinsics.yaml 为准，exam_gimbal.urdf 内已写一致默认值）
USE_MODEL="${1:-model}"     # 传 nomodel 可关闭
if [ "$USE_MODEL" != "nomodel" ] && [ -n "$URDF" ]; then
  echo "[启动] robot_state_publisher（URDF 示意模型）"
  ros2 run robot_state_publisher robot_state_publisher --ros-args -p robot_description:="$(cat "$URDF")" &
  RSP_PID=$!
else
  echo "[跳过] URDF 示意模型（nomodel 或缺文件）"
fi

# 2) 启动可视化+调参节点（保持运行）
echo "[启动] exam_vision 节点（图像/角点/重投影/目标位姿 + 实时参数）"
echo "        另开终端调参：ros2 param set /exam_vision conf_th 0.7"
python3 "$HERE/vision_publisher.py" \
  --ros-args \
  -p scene_json:="$SCENE" \
  -p video_path:="$VIDEO" \
  -p model_path:="$MODEL" \
  -p config_dir:="$CONFIG" &
NODE_PID=$!

# 3) 启动 foxglove_bridge（若已安装）
if ros2 pkg prefix foxglove_bridge >/dev/null 2>&1; then
  echo "[启动] foxglove_bridge（ws://localhost:8765）"
  ros2 run foxglove_bridge foxglove_bridge --ros-args -p port:=8765 &
  BRIDGE_PID=$!
  echo "[提示] Foxglove Studio 连接 ws://localhost:8765 并导入布局:"
  echo "        $PKG/foxglove/layout.json"
fi

echo "[就绪] Ctrl+C 结束全部节点"
trap 'kill $NODE_PID ${BRIDGE_PID:-} ${RSP_PID:-} 2>/dev/null; exit 0' INT TERM
wait
