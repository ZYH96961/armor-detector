# -*- coding: utf-8 -*-
"""
阶段3 模块：export —— 【导出】逐帧姿态表 frame_pose.csv

做什么：
  把带姿态的匹配结果写成 CSV，列顺序由 config.OUTPUT_COLUMNS 定义。
为什么：
  阶段4 PnP 需要"每一帧 → 类别/角点 → 云台 rpy → 弹速"的对应关系，
  把同步结果落盘后，下游直接按 frame 关联即可，不必重跑同步。
  未匹配的帧不写行（本数据包实测 6180 帧全部匹配，故无缺失）。
输入：pose.attach_pose() 的输出 + 目标 CSV 路径。
输出：磁盘上的 CSV 文件。
"""
import csv
from config import OUTPUT_COLUMNS


def write_csv(path, matches):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for m in matches:
            if m["matched"]:
                w.writerow(m)
