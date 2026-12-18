
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "ros2_node.static_tf_publisher")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ROS2 静态 TF 发布节点（在装了 ROS2 的容器里运行，本工作容器无 ROS2 仅备用）。

做什么：
  读 main.py 生成的 tf_static.json，把里面的 TransformStamped 列表用
  tf2_ros.StaticTransformBroadcaster 发布到 /tf_static；可选再读 target_tf.json
  用普通 TransformBroadcaster 发布目标位姿到 /tf。

为什么：
  离线模块把 TF 数值算对了，但验收要求 tf2_echo / Foxglove 能查到链，
  必须在 ROS2 里真正发布。这个节点是"数值 → 真实 TF"的桥：
  离线算一次、导出 JSON，ROS2 容器里 ROS 无关地加载发布，避免两边重复实现变换。

运行（ROS2 容器）：
  source /opt/ros/humble/setup.bash   # 或 jazzy
  python3 static_tf_publisher.py /path/to/tf_static.json [target_tf.json]
  另开终端：ros2 run tf2_ros tf2_echo base_link camera_link
           ros2 run tf2_tools view_frames
"""

import sys
import json


def load_tf_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("transforms", [])


def to_msg(t, stamp, Vector3, Quaternion, TransformStamped):
    """dict → geometry_msgs/TransformStamped。"""
    m = TransformStamped()
    m.header.stamp = stamp
    m.header.frame_id = t["header"]["frame_id"]
    m.child_frame_id = t["child_frame_id"]
    tr, ro = t["transform"]["translation"], t["transform"]["rotation"]
    m.transform.translation = Vector3(x=tr["x"], y=tr["y"], z=tr["z"])
    m.transform.rotation = Quaternion(x=ro["x"], y=ro["y"], z=ro["z"], w=ro["w"])
    return m


def main():
    import rclpy
    from rclpy.node import Node
    from geometry_msgs.msg import Vector3, Quaternion, TransformStamped
    from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

    if len(sys.argv) < 2:
        log.important("用法: python3 static_tf_publisher.py tf_static.json [target_tf.json]")
        return
    static = load_tf_json(sys.argv[1])
    targets = load_tf_json(sys.argv[2]) if len(sys.argv) > 2 else []

    rclpy.init()
    node = Node("exam_static_tf_publisher")
    sb = StaticTransformBroadcaster(node)
    tb = TransformBroadcaster(node)
    static_msgs = [to_msg(t, node.get_clock().now().to_msg(),
                          Vector3, Quaternion, TransformStamped) for t in static]
    target_msgs = [to_msg(t, node.get_clock().now().to_msg(),
                          Vector3, Quaternion, TransformStamped) for t in targets]
    count = [0]

    def publish():
        # 前几次重复发布，避免节点刚上线、订阅者未建好时首帧丢失；
        # 静态 TF 是 transient_local 锁存，重复发同一变换无副作用。
        count[0] += 1
        stamp = node.get_clock().now().to_msg()
        for m in static_msgs:
            m.header.stamp = stamp
        sb.sendTransform(static_msgs)
        if target_msgs:
            for m in target_msgs:
                m.header.stamp = stamp
            tb.sendTransform(target_msgs)
        if count[0] <= 5:
            node.get_logger().info("已发布 %d 段静态 TF + %d 个目标（第 %d 次）" %
                                   (len(static), len(targets), count[0]))

    # 启动即发一次，之后 1s 一次共 5 次，然后停定时器但节点继续存活维持锁存
    timer = node.create_timer(1.0, publish)
    publish()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
