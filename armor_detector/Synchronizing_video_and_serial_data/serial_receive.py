# -*- coding: utf-8 -*-
"""
阶段3 模块：serial_receive —— 【读入】串口记录（云台姿态 / 弹速）

做什么：
  读 serial_receive.csv，返回 (times, records)：
  times 是 int 纳秒时间戳列表，records 是含 roll/pitch/yaw/bullet_speed 的字典列表。
为什么：
  1. 该文件带 UTF-8 BOM，必须用 encoding='utf-8-sig'，否则第一列列名变成
     '\\ufeffbag_timestamp_ns'，按列名取值会 KeyError。
  2. 只保留后续会用到的 4 个字段，裁判系统血量等字段不加载，省内存也少干扰。
  3. 这里保留原始数值（度）；度→弧度留给 pose.py 专门处理，职责单一。
  时间戳同样用 int 读，理由见 video_timestamps.py。
输入：serial_receive.csv 路径。
输出：(list[int] times, list[dict] records)，两者下标一一对应，按时间升序。
"""
import csv

FIELDS = ("roll", "pitch", "yaw", "bullet_speed")


def read_serial(path):
    times, records = [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            t = int(r["bag_timestamp_ns"])
            times.append(t)
            records.append({"t": t, **{k: float(r[k]) for k in FIELDS}})
    return times, records
