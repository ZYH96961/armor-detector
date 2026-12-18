
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "tf_tree.static_msg")

# -*- coding: utf-8 -*-
"""
【TF 树 ②】把 TF 链导出成 ROS2 tf2_msgs/TFMessage 格式的 JSON + 发布脚本。

做什么：
  to_tf_message()   把每段 T 转成 TransformStamped dict（header/child_frame_id/
                    transform.translation{x,y,z} + rotation{x,y,z,w}），
                    写成 tf_static.json（ROS2 tf2_msgs/msg/TFMessage 的 JSON 表示）。
  write_publish_sh()生成 publish_tf.sh：在 ROS2 容器里用 ros2 topic pub 一次性发布
                    /tf_static（静态变换），并给出 tf2_echo 核对命令。

为什么：
  验收要 "tf2_echo 能查到完整链"。本容器没 ROS2，先把数值按 TFMessage 结构导出；
  到 ROS2 容器里，用 ros2 topic pub /tf_static 或 ros2_node/static_tf_publisher.py
  发布后，tf2_echo / view_frames 就能查到链。消息结构严格对齐 ROS2 字段，
  避免到时候手工拼 YAML 拼错顺序（四元数是 x,y,z,w，不是 w,x,y,z）。

输入输出：
  to_tf_message(chain) -> list[dict]
  write_static(tf_msgs, json_path, sh_path, target_tf_msgs=None) -> 写文件
"""

import json
import os
from frame_math.rotation import R_to_quaternion


def _transform_stamped(parent, child, T):
    """一段父子变换 → ROS2 TransformStamped 风格 dict。"""
    t = T[:3, 3]
    q = R_to_quaternion(T[:3, :3])
    return {
        "header": {"frame_id": parent},
        "child_frame_id": child,
        "transform": {
            "translation": {"x": float(t[0]), "y": float(t[1]), "z": float(t[2])},
            "rotation": {"x": float(q[0]), "y": float(q[1]),
                         "z": float(q[2]), "w": float(q[3])},
        },
    }


def to_tf_message(chain):
    """TF 链 → TransformStamped 列表（静态两段）。"""
    return [_transform_stamped(e["parent"], e["child"], e["T"])
            for e in chain["edges"]]


def targets_to_tf_message(targets):
    """目标位姿列表 → 动态目标 TF（parent=base_link, child=armor_<frame>_<slot>）。

    child 必须用全局唯一 slot：离线 corners CSV 里同帧多目标 armor 列全是 0，
    若用 (frame,armor) 命名会重复（armor_0_0 出现两次），TF2 里同名 frame
    互相覆盖、Foxglove 显示不全。用 enumerate 的序号保证唯一。
    """
    out = []
    for slot, t in enumerate(targets):
        T = t["T_base_armor"]
        child = "armor_%d_%d" % (t["frame"], slot)
        out.append(_transform_stamped("base_link", child, T))
    return out


def _yaml_inline(tf_msgs):
    """把 TFMessage 转成一行的 ROS2 topic pub 参数（YAML 内联）。"""
    def one(m):
        tr = m["transform"]["translation"]
        ro = m["transform"]["rotation"]
        return ("{header: {frame_id: %s}, child_frame_id: %s, "
                "transform: {translation: {x: %.9f, y: %.9f, z: %.9f}, "
                "rotation: {x: %.9f, y: %.9f, z: %.9f, w: %.9f}}}" %
                (m["header"]["frame_id"], m["child_frame_id"],
                 tr["x"], tr["y"], tr["z"], ro["x"], ro["y"], ro["z"], ro["w"]))
    parts = ", ".join(one(m) for m in tf_msgs)
    return "{transforms: [" + parts + "]}"


def write_target_tf(target_tf_msgs, json_path):
    """把目标位姿 TFMessage 写成 JSON（与静态 TF 同结构，集中在此模块）。"""
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"transforms": target_tf_msgs}, f, ensure_ascii=False, indent=2)
    log.important("[输出] 目标位姿 TF: %s（%d 个）" % (json_path, len(target_tf_msgs)))


def write_static(tf_msgs, json_path, sh_path, target_tf_msgs=None, target_json_path=None):
    """写 tf_static.json + publish_tf.sh 并打印路径。"""
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"transforms": tf_msgs}, f, ensure_ascii=False, indent=2)
    log.important("[输出] 静态 TF 消息: %s（%d 段）" % (json_path, len(tf_msgs)))

    # 关键：不能用 `ros2 topic pub -1 /tf_static`。
    # /tf_static 需要 transient_local(锁存) QoS，而 topic pub 默认 volatile，
    # 且 -1 发完就退出——表现为 "Waiting for at least 1 matching subscription(s)"，
    # tf2 根本收不到，tf2_echo 自然查不到帧。
    # 正确做法：跑 StaticTransformBroadcaster 节点（内部就是 transient_local），
    # 保持运行，另开终端 tf2_echo 核对。
    lines = [
        "#!/bin/bash",
        "# 在 ROS2 容器里执行：bash publish_tf.sh",
        "# ★ 保持本终端运行（Ctrl+C 退出）；另开终端执行下面的 tf2_echo 核对。",
        "# 静态 TF 用 StaticTransformBroadcaster 发布（transient_local 锁存），",
        "# 不要用 `ros2 topic pub -1 /tf_static`：它是 volatile 且发完即退，tf2 收不到。",
        "source /opt/ros/humble/setup.bash 2>/dev/null || source /opt/ros/jazzy/setup.bash 2>/dev/null || true",
        'HERE="$(cd "$(dirname "$0")" && pwd)"',
        'NODE="$HERE/Coordinate_transform_and_TF/ros2_node/static_tf_publisher.py"',
        'TF="$HERE/%s"' % os.path.basename(json_path),
        'TARGET="$HERE/%s"' % (os.path.basename(target_json_path) if target_json_path else "target_tf.json"),
        'if [ ! -f "$NODE" ]; then echo "找不到节点 $NODE —— 请把整个 Coordinate_transform_and_TF/ 同步进容器"; exit 1; fi',
        'if [ -f "$TARGET" ]; then python3 "$NODE" "$TF" "$TARGET"',
        'else python3 "$NODE" "$TF"; fi',
        "",
        "# 另开终端核对：",
        "#   ros2 run tf2_ros tf2_echo base_link camera_link",
        "#   ros2 run tf2_ros tf2_echo camera_link camera_optical_frame",
        "#   ros2 run tf2_tools view_frames   # 生成 frames.pdf 看整棵树",
    ]
    with open(sh_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    log.important("[输出] ROS2 发布脚本: %s" % sh_path)
    log.important("[提示] 静态 TF 须用 StaticTransformBroadcaster 持续发布；bash publish_tf.sh 后保持运行，另开终端 tf2_echo 核对")
