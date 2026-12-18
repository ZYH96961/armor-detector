# -*- coding: utf-8 -*-
"""
阶段3 模块：pose —— 【提取】云台姿态与弹速，度 → 弧度

做什么：
  把匹配结果里的 record 展开成 roll/pitch/yaw（deg 与 rad 两版）和 bullet_speed。
为什么：
  串口 CSV 里的姿态是【度】（pitch 约 -17.7，yaw 约 0~7），
  而 TF / URDF 约定是【弧度】（rpy 绕固定轴 x→y→z）。
  如果直接把度塞进 TF，云台会疯转——这是阶段5最容易踩的单位坑。
  这里同时导出 deg 与 rad：deg 给人看、对原始串口，rad 给阶段5直接用。
输入：matching.sync_all() 的原始匹配结果。
输出：list[dict]，字段与 config.OUTPUT_COLUMNS 一致（未匹配帧对应字段为 None）。
"""
import math


def attach_pose(matches):
    out = []
    for m in matches:
        rec = m["record"]
        row = {
            "matched": m["matched"],
            "frame": m["frame"],
            "video_ts_ns": m["video_ts_ns"],
            "serial_ts_ns": m["serial_ts_ns"],
            "dt_ns": m["dt_ns"],
            "roll_deg": None, "pitch_deg": None, "yaw_deg": None,
            "roll_rad": None, "pitch_rad": None, "yaw_rad": None,
            "bullet_speed": None,
        }
        if rec is not None:
            row["roll_deg"] = rec["roll"]
            row["pitch_deg"] = rec["pitch"]
            row["yaw_deg"] = rec["yaw"]
            row["bullet_speed"] = rec["bullet_speed"]
            row["roll_rad"] = math.radians(rec["roll"])
            row["pitch_rad"] = math.radians(rec["pitch"])
            row["yaw_rad"] = math.radians(rec["yaw"])
        out.append(row)
    return out
