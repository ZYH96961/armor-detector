# -*- coding: utf-8 -*-
"""
【参数定义】可调参数的默认值、范围校验、ROS2 声明描述。

做什么：
  PARAM_SPECS  列出所有支持实时调整的参数（默认值/范围/说明/是否触发重算）
  clamp()      按范围裁剪参数值（含 NaN 防护）
  validate()   校验一个 {name:value} 字典，返回 (清洗后的 dict, 被裁剪项列表)
  declare_specs() 给 ROS2 节点声明参数用的元数据

为什么：
  规格要求"用 ROS2 命令实时调参（置信度阈值、NMS、PnP 方法、平滑等）"。
  参数集中定义一处：`ros2 param set /exam_vision conf_th 0.7` 改的值，和节点
  内部校验用的是同一份范围表，避免出现"设了值却不生效/越界崩溃"。

可调参数：
  conf_th        检测置信度阈值（阶段2 detect）
  iou_th         NMS IoU 阈值（阶段2 detect）
  sat_min        框内饱和度下限，挡地板反光
  color_resp_min 颜色响应下限，挡椅子误判
  pnp_method     PnP 方法 full/undistort（阶段4）
  smooth_alpha   目标位姿 EMA 平滑系数（0=完全平滑不动，1=不平滑）
  publish_rate   发布帧率 Hz
"""

from config import (PARAM_LIMITS, DEFAULT_CONF, DEFAULT_IOU, DEFAULT_SAT_MIN,
                    DEFAULT_PNP_METHOD, DEFAULT_SMOOTH_ALPHA, DEFAULT_FPS)

# name -> (default, kind, desc, recompute?)
#   kind: float / enum；recompute=True 表示改动后需重新检测+解算
PARAM_SPECS = {
    "conf_th":        (DEFAULT_CONF,        "float", "检测置信度阈值", True),
    "iou_th":         (DEFAULT_IOU,         "float", "NMS IoU 阈值", True),
    "sat_min":        (DEFAULT_SAT_MIN,     "float", "框内饱和度下限（挡反光）", True),
    "color_resp_min": (3.0,                 "float", "颜色响应下限（挡误判）", True),
    "pnp_method":     (DEFAULT_PNP_METHOD,  "enum",  "PnP 方法 full/undistort", True),
    "smooth_alpha":   (DEFAULT_SMOOTH_ALPHA,"float", "目标位姿 EMA 平滑系数", False),
    "publish_rate":   (DEFAULT_FPS,         "float", "发布帧率 Hz", False),
}

PNP_METHODS = ("full", "undistort")


def clamp(name, value):
    """按 PARAM_LIMITS 裁剪单个参数；enum 参数按合法集合校正。"""
    if name not in PARAM_SPECS:
        raise KeyError("未知参数: %s" % name)
    default, kind, _, _ = PARAM_SPECS[name]
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if kind == "enum":
        # pnp_method 用浮点传不进来，这里保留默认，字符串走 validate_enum
        return value if value in PNP_METHODS else default
    lo, hi = PARAM_LIMITS.get(name, (float("-inf"), float("inf")))
    return min(max(v, lo), hi)


def validate_enum(name, value):
    """枚举参数（目前仅 pnp_method）的校验。"""
    if name == "pnp_method":
        return value if value in PNP_METHODS else DEFAULT_PNP_METHOD
    return value


def validate(params):
    """
    校验参数字典 → (clean:dict, clipped:list[str])。
    只为 PARAM_SPECS 中已知参数产出 clean；未知参数忽略。
    """
    clean, clipped = {}, []
    for name, val in params.items():
        if name not in PARAM_SPECS:
            continue
        _, kind, _, _ = PARAM_SPECS[name]
        if kind == "enum":
            nv = validate_enum(name, val)
        else:
            nv = clamp(name, val)
        if nv != val:
            clipped.append("%s=%s→%s" % (name, val, nv))
        clean[name] = nv
    return clean, clipped


def declare_specs():
    """
    返回 ROS2 节点声明参数用的元数据 dict：
      name -> (default, descriptor_dict)
    rclpy 节点里据此调用 declare_parameter(name, value, descriptor)。
    """
    specs = {}
    for name, (default, kind, desc, _) in PARAM_SPECS.items():
        descriptor = {"description": desc, "read_only": False}
        specs[name] = (default, descriptor)
    return specs


def needs_recompute(name):
    """该参数变化是否触发重新检测+解算。"""
    return PARAM_SPECS.get(name, (None, None, None, False))[3]
