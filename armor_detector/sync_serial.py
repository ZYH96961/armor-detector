# -*- coding: utf-8 -*-
"""
阶段 3：视频帧 / 串口数据同步 + 云台姿态获取

任务（见 official_data/阶段 3：视频串口同步与云台姿态.txt）：
  - 读 timestamps.csv，取每帧的 bag_timestamp_ns
  - 读 serial_receive.csv，对每个视频帧找 bag_timestamp_ns 最近邻的一条串口记录
  - 绝不用视频播放时刻做同步（播放时刻被均匀化，不是真实采集时刻）
  - 从匹配记录取 roll/pitch/yaw（云台姿态）、bullet_speed（弹速）
  - 验收：任取几帧能打印对应 rpy 与弹速，时间差在合理范围

关键坑（写进代码注释，讲课时用）：
  1. bag_timestamp_ns ~1.79e18，超过 float64 的 2^53 精确整数上限，
     必须用 Python int 读；转 float 会丢 ~100ns 精度，最近邻会选错。
  2. serial_receive.csv 带 UTF-8 BOM，用 encoding='utf-8-sig' 读，
     否则第一列列名变成 '\\ufeffbag_timestamp_ns'。
  3. 串口 CSV 中 roll/pitch/yaw 的数值是【度】(pitch 约 -17.7，yaw 约 0~7)，
     而后续 TF / URDF 约定是【弧度】，下游使用前必须 math.radians() 转换。
     本脚本 deg 与 rad 两版都给出，避免阶段 5 踩单位坑。
  4. 两个 CSV 都按 bag_timestamp_ns 升序，用 bisect 做最近邻 O(log M)；
     也可用双指针 O(N+M) 在线匹配（视频流场景）。
  5. 实测数据里有串口空档：frame 6057~6061 附近串口连续 113.8ms 无消息，
     最近邻误差最大 55.4ms。这是数据本身的缺口，不是同步算法错。
     这些帧的姿态是"旧值"，阶段 4/5 使用时需按 dt_ns 标记。

运行：
  python3 sync_serial.py
  python3 sync_serial.py --samples 0,100,240,1000,6179 --check
  python3 sync_serial.py --out frame_pose.csv        # 供阶段 4 PnP 使用
"""

import argparse
import csv
import math
import os
import sys
from bisect import bisect_left

DEFAULT_DATA_DIR = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "official_data", "data")
)
DEFAULT_SAMPLES = "0,1,100,240,1000,3000,6179"


def read_video_timestamps(path):
    """返回 [(frame, bag_timestamp_ns), ...]，时间戳保持 int。"""
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["frame"]), int(r["bag_timestamp_ns"])))
    return rows


def read_serial(path):
    """返回 (times, records)；times 是 int 列表，records 保留需要的字段。"""
    times, records = [], []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            times.append(int(r["bag_timestamp_ns"]))
            records.append({
                "t": times[-1],
                "roll_deg": float(r["roll"]),
                "pitch_deg": float(r["pitch"]),
                "yaw_deg": float(r["yaw"]),
                "bullet_speed": float(r["bullet_speed"]),
            })
    return times, records


def match_frame(t, times, records):
    """单帧最近邻：返回 (record, dt_ns)，dt_ns = 视频帧时间戳 - 串口时间戳。"""
    if not times:
        return None, None
    i = bisect_left(times, t)
    cands = []
    if i < len(times):
        cands.append(i)
    if i > 0:
        cands.append(i - 1)
    j = min(cands, key=lambda k: abs(t - times[k]))
    return records[j], t - times[j]


def sync_all(video_rows, times, records):
    """逐帧同步，返回 list[dict]，含 deg 与 rad 两种姿态。"""
    out = []
    for frame, t in video_rows:
        rec, dt_ns = match_frame(t, times, records)
        if rec is None:
            out.append({"frame": frame, "video_ts_ns": t, "matched": False,
                        "dt_ns": None, "serial_ts_ns": None,
                        "roll_deg": None, "pitch_deg": None, "yaw_deg": None,
                        "roll_rad": None, "pitch_rad": None, "yaw_rad": None,
                        "bullet_speed": None})
            continue
        out.append({
            "frame": frame, "video_ts_ns": t, "matched": True,
            "serial_ts_ns": rec["t"], "dt_ns": dt_ns,
            "roll_deg": rec["roll_deg"], "pitch_deg": rec["pitch_deg"],
            "yaw_deg": rec["yaw_deg"],
            # 串口给的是度；TF/URDF 用弧度（绕固定轴 x->y->z）
            "roll_rad": math.radians(rec["roll_deg"]),
            "pitch_rad": math.radians(rec["pitch_deg"]),
            "yaw_rad": math.radians(rec["yaw_deg"]),
            "bullet_speed": rec["bullet_speed"],
        })
    return out


def percentile(vals, p):
    s = sorted(vals)
    if not s:
        return float("nan")
    k = min(len(s) - 1, int(round((len(s) - 1) * p)))
    return s[k]


def write_csv(path, matches):
    cols = ["frame", "video_ts_ns", "serial_ts_ns", "dt_ns",
            "roll_deg", "pitch_deg", "yaw_deg",
            "roll_rad", "pitch_rad", "yaw_rad", "bullet_speed"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for m in matches:
            if m["matched"]:
                w.writerow(m)


def main():
    ap = argparse.ArgumentParser(description="阶段3：视频帧与串口最近邻同步")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR,
                    help="含 timestamps.csv / serial_receive.csv 的目录")
    ap.add_argument("--samples", default=DEFAULT_SAMPLES,
                    help="要打印的帧号，逗号分隔；默认 %s" % DEFAULT_SAMPLES)
    ap.add_argument("--out", default=None, help="导出合并后的 CSV（供阶段4使用）")
    ap.add_argument("--check", action="store_true", help="按容差做验收，失败退出码非0")
    ap.add_argument("--tolerance-ms", type=float, default=60.0,
                    help="最近邻时间差容差，默认 60ms（容纳实测 113.8ms 串口空档）")
    args = ap.parse_args()

    ts_path = os.path.join(args.data_dir, "timestamps.csv")
    ser_path = os.path.join(args.data_dir, "serial_receive.csv")

    print("[1] reading", ts_path)
    video_rows = read_video_timestamps(ts_path)
    print("    video frames:", len(video_rows),
          "range:", video_rows[0][1], "~", video_rows[-1][1])

    print("[2] reading", ser_path)
    times, records = read_serial(ser_path)
    print("    serial messages:", len(records),
          "range:", times[0], "~", times[-1])

    if times != sorted(times):
        print("WARN: serial timestamps not strictly sorted; bisect needs sorted input")

    print("[3] nearest-neighbor matching by bag_timestamp_ns ...")
    matches = sync_all(video_rows, times, records)
    dts = [abs(m["dt_ns"]) for m in matches if m["matched"]]
    unmatched = sum(1 for m in matches if not m["matched"])

    print("    matched: %d/%d, unmatched: %d" % (len(dts), len(matches), unmatched))
    print("    |dt| ms  mean=%.3f  p50=%.3f  p95=%.3f  max=%.3f" % (
        sum(dts) / len(dts) / 1e6,
        percentile(dts, 0.5) / 1e6,
        percentile(dts, 0.95) / 1e6,
        max(dts) / 1e6))
    warn = [m["frame"] for m in matches if m["matched"] and abs(m["dt_ns"]) > 5e6]
    if warn:
        print("    WARN: %d frames with |dt|>5ms (serial gap): %s ... max=%.3fms" % (
            len(warn), ",".join(str(f) for f in warn[:12]),
            max(abs(m["dt_ns"]) for m in matches) / 1e6))

    print("[4] sample frames (roll/pitch/yaw: deg -> rad):")
    sample_ids = [int(x) for x in args.samples.split(",") if x.strip()]
    by_frame = {m["frame"]: m for m in matches}
    for fid in sample_ids:
        m = by_frame.get(fid)
        if not m or not m["matched"]:
            print("    frame %d: NO MATCH" % fid)
            continue
        print("    frame %5d  dt=%+7.3f ms | rpy=(%7.3f,%7.3f,%7.3f) deg "
              "-> (%+7.4f,%+7.4f,%+7.4f) rad | bullet_speed=%.2f" % (
                  fid, m["dt_ns"] / 1e6,
                  m["roll_deg"], m["pitch_deg"], m["yaw_deg"],
                  m["roll_rad"], m["pitch_rad"], m["yaw_rad"],
                  m["bullet_speed"]))

    if args.out:
        write_csv(args.out, matches)
        print("[5] wrote", args.out)

    if args.check:
        tol_ns = args.tolerance_ms * 1e6
        bad = sum(1 for d in dts if d > tol_ns)
        if unmatched or bad:
            print("CHECK FAILED: unmatched=%d, |dt|>%.1fms: %d" % (
                unmatched, args.tolerance_ms, bad))
            sys.exit(1)
        print("CHECK PASSED: all frames matched, |dt| <= %.1f ms" % args.tolerance_ms)


if __name__ == "__main__":
    main()
