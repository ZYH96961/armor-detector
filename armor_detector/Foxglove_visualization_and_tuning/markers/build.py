# -*- coding: utf-8 -*-
"""
【Marker 构造】scene → visualization_msgs/Marker / MarkerArray 的纯 dict。

做什么：
  corners_marker()   检测角点 → 绿球（POINTS/SPHERE_LIST，frame=camera_optical_frame）
  reproj_marker()    重投影点 → 红球
  error_marker()     检测↔重投影误差连线 → 黄线（LINE_LIST）
  targets_marker_array() 目标 base 位姿 → 蓝色箭头 + 距离文字（frame=base_link）

为什么：
  Marker 用纯 dict 表达（不是 rclpy 对象），好处有二：
    1) 离线无 ROS2 也能构造 + 自检 + 存 JSON；
    2) ROS2 节点里只做 dict→msg 的机械填充，字段顺序集中在一处，不易错。
  角点/重投影是 2D 像素，放在 camera_optical_frame 上用固定深度 z=1m 显示，
  供 3D 面板与图像对照；目标位姿是真实 3D 米级，放 base_link。

输入输出：见各函数 docstring。颜色 RGB 0~1，四元数 xyzw。
"""

from config import (COLOR_GREEN, COLOR_RED, COLOR_BLUE, COLOR_YELLOW)


def _header(frame_id, ns=""):
    return {"frame_id": frame_id, "ns": ns}


def corners_marker(scene, stamp=None):
    """检测角点 → 绿球 Marker（SPHERE_LIST，z=1m 固定深度）。"""
    pts = []
    for t in scene.get("targets", []):
        for x, y in t.get("corners", []):
            pts.append([float(x), float(y), 1.0])
    return {
        "header": _header("camera_optical_frame", "corners"),
        "ns": "corners", "id": 0, "type": 8, "action": 0,  # SPHERE_LIST=8
        "pose": {"position": [0, 0, 0], "orientation": [0, 0, 0, 1]},
        "scale": [0.02, 0.02, 0.02],
        "color": list(COLOR_GREEN) + [1.0],
        "points": pts,
    }


def reproj_marker(scene):
    """重投影点 → 红球 Marker。"""
    pts = []
    for t in scene.get("targets", []):
        for x, y in t.get("reproj", []):
            pts.append([float(x), float(y), 1.0])
    return {
        "header": _header("camera_optical_frame", "reproj"),
        "ns": "reproj", "id": 0, "type": 8, "action": 0,
        "pose": {"position": [0, 0, 0], "orientation": [0, 0, 0, 1]},
        "scale": [0.026, 0.026, 0.026],
        "color": list(COLOR_RED) + [1.0],
        "points": pts,
    }


def error_marker(scene):
    """检测↔重投影误差连线 → 黄线 Marker（LINE_LIST=7）。"""
    segs = []
    for t in scene.get("targets", []):
        for d, p in zip(t.get("corners", []), t.get("reproj", [])):
            segs.append([float(d[0]), float(d[1]), 1.0])
            segs.append([float(p[0]), float(p[1]), 1.0])
    return {
        "header": _header("camera_optical_frame", "errors"),
        "ns": "errors", "id": 0, "type": 7, "action": 0,
        "pose": {"position": [0, 0, 0], "orientation": [0, 0, 0, 1]},
        "scale": [0.008, 0.008, 0.008],
        "color": list(COLOR_YELLOW) + [0.9],
        "points": segs,
    }


def targets_marker_array(scene):
    """
    目标 base 位姿 → MarkerArray：
      每个目标一个蓝色箭头（ARROW=0）表位置+朝向，一个距离文字（TEXT_VIEW_FACING=9）。
    """
    markers = []
    for t in scene.get("targets", []):
        idx = int(t.get("armor", 0))
        pos = t.get("pos_base", [0, 0, 0])
        q = t.get("quat", [0, 0, 0, 1])
        if not any(pos):
            continue
        markers.append({
            "header": _header("base_link", "targets"),
            "ns": "targets", "id": idx, "type": 0, "action": 0,
            "pose": {"position": [float(v) for v in pos],
                     "orientation": [float(v) for v in q]},
            "scale": [0.35, 0.08, 0.08],
            "color": list(COLOR_BLUE) + [1.0],
        })
        markers.append({
            "header": _header("base_link", "targets_text"),
            "ns": "targets_text", "id": idx, "type": 9, "action": 0,
            "pose": {"position": [float(pos[0]), float(pos[1]), float(pos[2]) + 0.15],
                     "orientation": [0, 0, 0, 1]},
            "scale": [0.0, 0.0, 0.16],
            "color": list(WHITE_RGB()) + [1.0],
            "text": "T%d %.2fm" % (idx, t.get("dist", 0.0)),
        })
    return markers


def WHITE_RGB():
    return (0.95, 0.95, 0.95)


def all_markers(scene):
    """一帧的全部 Marker（供节点一次发布）。"""
    return [corners_marker(scene), reproj_marker(scene), error_marker(scene)] + \
           targets_marker_array(scene)
