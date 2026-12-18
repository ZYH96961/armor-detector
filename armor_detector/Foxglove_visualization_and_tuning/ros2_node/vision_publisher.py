
from phase_log import get_logger, STAGE_FOXGLOVE  # noqa: E402
log = get_logger(STAGE_FOXGLOVE, "ros2_node.vision_publisher")

# -*- coding: utf-8 -*-
"""
【ROS2 节点】发布阶段6五要素 + 支持 ros2 param set 实时调参。

做什么：
  exam_vision 节点循环发布：
    /camera/image_raw      原始图像（从视频/离线图读取）
    /vision/image_overlay  画了绿框(检测)/红框(重投影)的叠加图
    /vision/corners        检测角点 Marker（绿球）
    /vision/reprojection   重投影点 Marker（红球）
    /vision/errors         误差连线 Marker（黄线）
    /vision/targets        目标 3D 位姿 MarkerArray（base_link，蓝箭头+文字）
  同时声明 ROS2 参数（conf_th/iou_th/sat_min/color_resp_min/pnp_method/
  smooth_alpha/publish_rate），用 add_on_set_parameters_callback 实时生效：
    改动"需重算"的参数时对当前帧重新检测+PnP+平滑，立刻更新发布内容。

为什么：
  Foxglove 通过 foxglove_bridge 订阅标准 ROS2 话题即可显示，无需专用 schema。
  把角点/重投影画进图像（Image 面板）+ 目标位姿发 MarkerArray（3D 面板）+ TF 树，
  就是验收要的"同屏同步一致"。参数走 ROS2 原生 param，学生用
  `ros2 param set /exam_vision conf_th 0.7` 就能改，教学上最贴近真实开发。

输入输出：
  运行：python3 ros2_node/vision_publisher.py [--model 0526.onnx] [--video ...]
        [--scene vision_scene.json] [--tf-static tf_static.json] [--target-tf target_tf.json]
  依赖：rclpy、sensor_msgs、visualization_msgs、geometry_msgs、cv2（均在容器 humble 里）
"""

import os
import sys
import json
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)          # Foxglove_visualization_and_tuning/
ROOT = os.path.dirname(PKG)          # armor_detector/ (= model/ in container)
for p in (PKG, ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)


def _load_json(path, default):
    """安全读 JSON（相对路径回退到 ROOT 和 PKG）。"""
    if not path:
        return default
    for cand in (path, os.path.join(ROOT, os.path.basename(path)),
                 os.path.join(PKG, os.path.basename(path))):
        if os.path.isfile(cand):
            with open(cand, "r", encoding="utf-8") as f:
                return json.load(f)
    log.important("[警告] 找不到 JSON: %s，使用默认" % path)
    return default


def dict_to_transform_stamped(d, Stamp, Vector3, Quaternion, TransformStamped):
    """阶段5 TFMessage dict → geometry_msgs/TransformStamped。"""
    m = TransformStamped()
    secs = int(d.get("header", {}).get("stamp", 0))
    m.header.stamp = Stamp(sec=secs, nanosec=0)
    m.header.frame_id = d["header"]["frame_id"]
    m.child_frame_id = d["child_frame_id"]
    tr = d["transform"]["translation"]
    ro = d["transform"]["rotation"]
    m.transform.translation = Vector3(x=float(tr["x"]), y=float(tr["y"]), z=float(tr["z"]))
    m.transform.rotation = Quaternion(x=float(ro["x"]), y=float(ro["y"]),
                                      z=float(ro["z"]), w=float(ro["w"]))
    return m


def marker_dict_to_msg(d, Stamp, Point, ColorRGBA, Vector3, Quaternion, Pose, Marker):
    """markers/build.py 的 Marker dict → visualization_msgs/Marker。"""
    m = Marker()
    m.header.stamp = Stamp(sec=int(time.time()), nanosec=0)
    m.header.frame_id = d["header"]["frame_id"]
    m.ns = d["ns"]; m.id = int(d["id"]); m.type = int(d["type"]); m.action = int(d["action"])
    pose = d["pose"]
    m.pose = Pose(
        position=Point(x=float(pose["position"][0]), y=float(pose["position"][1]),
                       z=float(pose["position"][2])),
        orientation=Quaternion(x=float(pose["orientation"][0]), y=float(pose["orientation"][1]),
                               z=float(pose["orientation"][2]), w=float(pose["orientation"][3])),
    )
    sc = d["scale"]
    m.scale = Vector3(x=float(sc[0]), y=float(sc[1]), z=float(sc[2]))
    col = d["color"]
    m.color = ColorRGBA(r=float(col[0]), g=float(col[1]), b=float(col[2]), a=float(col[3]))
    for p in d.get("points", []):
        m.points.append(Point(x=float(p[0]), y=float(p[1]), z=float(p[2])))
    if "text" in d:
        m.text = d["text"]
    return m


def main(args=None):
    import rclpy
    from rclpy.node import Node
    from rclpy.parameter import Parameter
    from std_msgs.msg import Header  # noqa: F401  确保包可用
    from builtin_interfaces.msg import Time as Stamp
    from geometry_msgs.msg import Vector3, Quaternion, Point, Pose, TransformStamped
    from std_msgs.msg import ColorRGBA
    from visualization_msgs.msg import Marker, MarkerArray
    from sensor_msgs.msg import Image as ImageMsg
    from rcl_interfaces.msg import SetParametersResult
    from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

    rclpy.init(args=args)
    node = Node("exam_vision")

    # ---- 载入参数定义并声明 ----
    from tuning import params as P
    param_state = {}
    for name, (default, _) in P.declare_specs().items():
        node.declare_parameter(name, default)
        param_state[name] = node.get_parameter(name).value

    # ---- 载入离线场景 + TF ----
    from markers.build import all_markers
    from overlay.draw import draw_scene
    from tuning.recompute import Recomputer

    # 文件路径参数（非实时调参对象，单独声明）
    for pname in ("scene_json", "video_path", "model_path", "config_dir"):
        if pname not in param_state:
            node.declare_parameter(pname, "")
    scene_json = node.get_parameter("scene_json").value or os.path.join(ROOT, "vision_scene.json")
    video_path = node.get_parameter("video_path").value or ""
    model_path = node.get_parameter("model_path").value or os.path.join(ROOT, "0526.onnx")
    config_dir = node.get_parameter("config_dir").value or os.path.join(ROOT, "..", "config")

    data = _load_json(scene_json, {"frames": []})
    scenes = data.get("frames", [])
    tf_static = _load_json(os.path.join(ROOT, "tf_static.json"), {"transforms": []})
    tf_target = _load_json(os.path.join(ROOT, "target_tf.json"), {"transforms": []})
    node.get_logger().info("载入 %d 帧场景 / %d 段静态TF / %d 个目标TF" %
                           (len(scenes), len(tf_static["transforms"]), len(tf_target["transforms"])))

    # ---- 发布者 ----
    pub_raw = node.create_publisher(ImageMsg, "/camera/image_raw", 10)
    pub_ovl = node.create_publisher(ImageMsg, "/vision/image_overlay", 10)
    pub_corners = node.create_publisher(Marker, "/vision/corners", 10)
    pub_reproj = node.create_publisher(Marker, "/vision/reprojection", 10)
    pub_errors = node.create_publisher(Marker, "/vision/errors", 10)
    pub_targets = node.create_publisher(MarkerArray, "/vision/targets", 10)
    sb = StaticTransformBroadcaster(node)
    tb = TransformBroadcaster(node)

    # 静态 TF 只发一次（latched）
    if tf_static["transforms"]:
        sb.sendTransform([
            dict_to_transform_stamped(t, Stamp, Vector3, Quaternion, TransformStamped)
            for t in tf_static["transforms"]
        ])
        node.get_logger().info("已发布 %d 段静态 TF" % len(tf_static["transforms"]))

    # ---- 重算器（可选：有 onnx 时实时调参才真正重新检测）----
    recomputer = None
    try:
        import cv2
        w = scenes[0]["image_wh"][0] if scenes and scenes[0].get("image_wh", [0, 0])[0] else 1624
        h = scenes[0]["image_wh"][1] if scenes and scenes[0].get("image_wh", [0, 0])[1] else 1240
        if os.path.isfile(model_path) and os.path.isdir(config_dir):
            recomputer = Recomputer(model_path, config_dir, (w, h), param_state)
            node.get_logger().info("实时调参已启用（重检测器就绪）")
        else:
            node.get_logger().warning("未找到 onnx/config，参数仅更新数值不重检测")
    except Exception as exc:
        node.get_logger().warning("重检测器初始化失败: %s" % exc)

    # ---- 参数回调：校验 + 触发重算 ----
    dirty = {"recompute": False}

    def on_param(parameters):
        # 注意：rclpy 的 on_set_parameters_callback 回调参数本身就是 List[Parameter]，
        # 不是带 .parameters 属性的 request 对象（曾因此报 AttributeError）。
        incoming = {p.name: p.value for p in parameters}
        clean, clipped = P.validate(incoming)
        for p in parameters:
            if p.name in clean:
                param_state[p.name] = clean[p.name]
            # pnp_method 是字符串，validate 的 enum 分支能处理
        if clipped:
            node.get_logger().warning("参数越界已裁剪: %s" % ", ".join(clipped))
        changed_recompute = any(P.needs_recompute(p.name) for p in parameters)
        if changed_recompute:
            dirty["recompute"] = True
        names = ",".join("%s=%s" % (p.name, param_state.get(p.name)) for p in parameters)
        node.get_logger().info("参数更新: %s%s" % (names, " → 将重算" if changed_recompute else ""))
        return SetParametersResult(successful=True)

    node.add_on_set_parameters_callback(on_param)

    # ---- 定时发布 ----
    idx = {"i": 0}

    def publish_once():
        # 关停竞态：Ctrl+C 后 rclpy 的 signal handler 先关 context，但定时器回调
        # 可能已排队，此时 publish 会抛 "context is invalid"。直接跳过即可。
        if not rclpy.ok():
            return
        i = idx["i"] % max(len(scenes), 1)
        sc = scenes[i] if scenes else {"frame": 0, "image_wh": [0, 0], "targets": []}

        # 参数变化 → 用当前帧视频重检测+PnP，覆盖 scene
        if dirty["recompute"] and recomputer is not None:
            try:
                import cv2
                frame_img = None
                if video_path and os.path.isfile(video_path):
                    cap = cv2.VideoCapture(video_path)
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(sc["frame"]))
                    ok, frame_img = cap.read()
                    cap.release()
                if frame_img is not None:
                    recomputer.set_params(param_state)
                    sc = recomputer.recompute(frame_img, frame=int(sc["frame"]))
                    node.get_logger().info("已按新参数重算帧 %d：%d 目标" %
                                           (sc["frame"], len(sc["targets"])))
            except Exception as exc:
                node.get_logger().error("重算失败: %s" % exc)
            dirty["recompute"] = False

        # 图像（原始/叠加）
        try:
            import cv2
            frame_img = None
            if video_path and os.path.isfile(video_path) and not dirty.get("recompute"):
                cap = cv2.VideoCapture(video_path)
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(sc["frame"]))
                ok, frame_img = cap.read()
                cap.release()
                if not ok:
                    frame_img = None
            if frame_img is not None:
                raw = frame_img
                ovl = draw_scene(raw, sc)
                h, w = raw.shape[:2]
                msg_raw = ImageMsg()
                msg_raw.header.stamp = Stamp(sec=int(time.time()), nanosec=0)
                msg_raw.header.frame_id = "camera_optical_frame"
                msg_raw.height, msg_raw.width = h, w
                msg_raw.encoding = "bgr8"; msg_raw.step = w * 3
                msg_raw.data = raw.tobytes()
                pub_raw.publish(msg_raw)
                msg_ovl = ImageMsg()
                msg_ovl.header = msg_raw.header
                msg_ovl.height, msg_ovl.width = h, w
                msg_ovl.encoding = "bgr8"; msg_ovl.step = w * 3
                msg_ovl.data = ovl.tobytes()
                pub_ovl.publish(msg_ovl)
        except Exception as exc:
            if rclpy.ok():
                node.get_logger().warn("图像发布跳过: %s" % exc)

        # Marker：角点/重投影/误差/目标
        try:
            mk = all_markers(sc)
            for m in mk[:3]:
                msg = marker_dict_to_msg(m, Stamp, Point, ColorRGBA, Vector3,
                                         Quaternion, Pose, Marker)
                {"corners": pub_corners, "reproj": pub_reproj,
                 "errors": pub_errors}[m["ns"]].publish(msg)
            arr = MarkerArray()
            for m in mk[3:]:
                arr.markers.append(marker_dict_to_msg(m, Stamp, Point, ColorRGBA,
                                                      Vector3, Quaternion, Pose, Marker))
            pub_targets.publish(arr)
        except Exception as exc:
            if rclpy.ok():
                node.get_logger().error("Marker 发布失败: %s" % exc)

        # 动态目标 TF（同样可能因关停竞态失败，捕获后静默跳过）
        if tf_target["transforms"]:
            try:
                tb.sendTransform([
                    dict_to_transform_stamped(t, Stamp, Vector3, Quaternion, TransformStamped)
                    for t in tf_target["transforms"]
                ])
            except Exception:
                if rclpy.ok():
                    node.get_logger().warn("目标 TF 发布失败")

        idx["i"] += 1

    rate_hz = float(param_state.get("publish_rate", 10.0))
    node.create_timer(1.0 / max(rate_hz, 1.0), publish_once)
    node.get_logger().info("exam_vision 就绪：%s" %
                           " | ".join(["%s=%.3g" % (k, v) for k, v in param_state.items()
                                       if isinstance(v, float)]))

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass  # Ctrl+C 正常退出，静默
    finally:
        # rclpy 的 signal handler 可能已 shutdown 过 context，重复调用会抛
        # "rcl_shutdown already called"，先判断 ok() 再关。
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
