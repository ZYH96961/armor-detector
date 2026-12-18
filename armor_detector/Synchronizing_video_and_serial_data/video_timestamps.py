# -*- coding: utf-8 -*-
"""
阶段3 模块：video_timestamps —— 【读入】逐帧真实采集时间戳

做什么：
  读 timestamps.csv，返回 [(frame, bag_timestamp_ns), ...]。
为什么：
  同步必须用 bag 里的真实采集时刻。视频播放时刻被均匀化（帧间隔看起来一样），
  和串口时间轴不是一回事；用它对齐会越跑越偏。
  时间戳约 1.79e18，超过 float64 的精确整数上限 2^53，必须用 int 读，
  float 会丢约 100ns 精度，可能让最近邻选错记录。
输入：timestamps.csv 路径。
输出：list[(int frame, int bag_timestamp_ns)]，按帧号升序。
"""
import csv


def read_video_timestamps(path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            # 关键：int() 而不是 float()——纳秒级时间戳不能丢精度
            rows.append((int(r["frame"]), int(r["bag_timestamp_ns"])))
    return rows
