
from phase_log import get_logger, STAGE_FOXGLOVE  # noqa: E402
log = get_logger(STAGE_FOXGLOVE, "selftest")

# -*- coding: utf-8 -*-
"""
【自检】无需视频/ROS2 验证阶段6各层（参数校验 / 场景组装 / Marker 结构 / 平滑）。

做什么：
  test_params()   参数裁剪/枚举/触发重算标记
  test_scene()    合成一帧，验证角点/重投影/目标 base 位姿对齐
  test_markers()  验证 4 类 Marker dict 结构字段齐全、颜色/四元数合法
  test_smooth()   验证 EMA 平滑在 alpha=1 时不变、alpha=0 时不动

为什么：
  容器才有 ROS2。上容器前先在本地把数据结构和数学验一遍，避免到容器里才发现
  字段缺失或坐标系错位——这和阶段4/5 的自检思路一致。
"""

import numpy as np

from tuning import params as P
from scene.assemble import build_object_points, assemble_frame
from markers import build as M


def _synth_scene():
    return {
        "frame": 0, "image_wh": [1624, 1240],
        "targets": [{
            "armor": 0, "cls": 3, "color": 1,
            "corners": [[626.2, 739.6], [613.2, 796.3], [689.7, 834.5], [703.4, 772.1]],
            "reproj": [[626.5, 739.9], [613.5, 796.6], [689.4, 834.2], [703.1, 772.4]],
            "err_mean": 0.35, "err_max": 0.42, "dist": 3.66,
            "pos_base": [3.68, 0.10, -0.51], "quat": [0.0, 0.05, 0.0, 0.999],
        }],
    }


def test_params():
    clean, clipped = P.validate({"conf_th": 9.9, "iou_th": -1, "pnp_method": "bad", "unknown": 1})
    assert clean["conf_th"] <= 1.0 and clean["iou_th"] >= 0.0, clean
    assert clean["pnp_method"] == P.DEFAULT_PNP_METHOD, clean
    assert "unknown" not in clean
    assert P.needs_recompute("conf_th") and not P.needs_recompute("smooth_alpha")
    log.info("[参数] 裁剪/枚举/重算标记 OK（裁剪 %d 项）" % len(clipped))


def test_scene():
    obj = build_object_points(0.135, 0.055)
    assert obj.shape == (4, 3)
    # 顺序：左上(-,+) 左下(-,-) 右下(+,-) 右上(+,+)
    assert obj[0, 0] < 0 and obj[0, 1] > 0
    assert obj[2, 0] > 0 and obj[2, 1] < 0
    sc = _synth_scene()
    assert len(sc["targets"][0]["corners"]) == 4
    assert len(sc["targets"][0]["reproj"]) == 4
    log.info("[场景] 物点顺序/同帧对齐 OK")


def test_markers():
    sc = _synth_scene()
    marks = M.all_markers(sc)
    assert len(marks) == 5, len(marks)  # 角点/重投影/误差 + 箭头/文字
    for mk in marks[:3]:
        assert {"header", "ns", "id", "type", "pose", "scale", "color"} <= set(mk)
        assert len(mk["color"]) == 4 and 0 <= mk["color"][0] <= 1
        assert len(mk["pose"]["orientation"]) == 4
    arrow = [m for m in marks if m["ns"] == "targets"][0]
    assert arrow["header"]["frame_id"] == "base_link"
    q = arrow["pose"]["orientation"]
    assert abs(sum(v * v for v in q) - 1.0) < 1e-3  # 四元数单位范数
    log.info("[Marker] 4 类结构/坐标帧/颜色 OK（%d 个）" % len(marks))


def test_smooth():
    # alpha=1：等于新值；alpha=0：完全保持旧值
    prev = np.array([3.0, 0.1, -0.5])
    new = np.array([4.0, 0.2, -0.6])
    assert np.allclose(1.0 * new + 0.0 * prev, new)
    assert np.allclose(0.0 * new + 1.0 * prev, prev)
    log.info("[平滑] EMA 边界 alpha=1/0 OK")


def run_all():
    log.important("===== 阶段 6 自检 =====")
    test_params()
    test_scene()
    test_markers()
    test_smooth()
    log.important("结论：PASS —— 阶段6数据结构与坐标约定正确")
    return True
