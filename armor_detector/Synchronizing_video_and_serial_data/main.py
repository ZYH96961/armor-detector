
from phase_log import get_logger, STAGE_SYNC  # noqa: E402
log = get_logger(STAGE_SYNC, "main")

# -*- coding: utf-8 -*-
"""
阶段3 根模块：main —— 流程总控 + 命令行 + 验收打印

做什么：
  按"读入 → 匹配 → 提取姿态 → 统计 → 抽样打印 → 导出 → 验收"串联各模块。
为什么：
  各功能模块只做一件事，流程编排集中在这里；换数据源或加一步（比如插值补空档）
  只需改这一处，不动匹配/统计逻辑。

运行（在 armor_detector/ 下）：
  python3 Synchronizing_video_and_serial_data/main.py --check --out frame_pose.csv
  python3 Synchronizing_video_and_serial_data/main.py --samples 0,240,6179
导入约定：全用绝对导入，配 `python3 目录/main.py` 启动；不要混用相对导入。
"""
import argparse
import os
import sys

from config import (DEFAULT_DATA_DIR, DEFAULT_SAMPLES, CHECK_TOLERANCE_MS,
                    WARN_TOLERANCE_MS)
from video_timestamps import read_video_timestamps
from serial_receive import read_serial
from matching import sync_all
from pose import attach_pose
from stats import summarize
from export import write_csv


def main():
    ap = argparse.ArgumentParser(description="阶段3：视频帧与串口最近邻同步")
    ap.add_argument("--data-dir", default=DEFAULT_DATA_DIR,
                    help="含 timestamps.csv / serial_receive.csv 的目录")
    ap.add_argument("--samples", default=DEFAULT_SAMPLES,
                    help="要打印的帧号，逗号分隔")
    ap.add_argument("--out", default=None, help="导出合并后的 CSV（供阶段4使用）")
    ap.add_argument("--check", action="store_true", help="按容差做验收，失败退出码非0")
    ap.add_argument("--tolerance-ms", type=float, default=CHECK_TOLERANCE_MS,
                    help="最近邻时间差容差，默认 60ms（容纳实测串口空档）")
    args = ap.parse_args()

    ts_path = os.path.join(args.data_dir, "timestamps.csv")
    ser_path = os.path.join(args.data_dir, "serial_receive.csv")
    if not os.path.isfile(ts_path) or not os.path.isfile(ser_path):
        log.important("ERROR: data files not found under: %s" % args.data_dir)
        log.info("       expected timestamps.csv + serial_receive.csv there.")
        log.info("       pass --data-dir /path/to/data explicitly if auto-detect failed.")
        sys.exit(1)

    log.info("[0] data dir: %s" % (args.data_dir))
    log.info("[1] read video timestamps: %s" % (ts_path))
    video_rows = read_video_timestamps(ts_path)
    log.info("    frames=%d  range=%d ~ %d" % (
        len(video_rows), video_rows[0][1], video_rows[-1][1]))

    log.info("[2] read serial: %s" % (ser_path))
    times, records = read_serial(ser_path)
    log.info("    messages=%d  range=%d ~ %d" % (
        len(records), times[0], times[-1]))
    if times != sorted(times):
        log.info("    WARN: serial timestamps not sorted; bisect needs sorted input")

    log.info("[3] nearest-neighbor matching by bag_timestamp_ns ...")
    raw = sync_all(video_rows, times, records)
    matches = attach_pose(raw)

    log.info("[4] verify time error")
    s = summarize(matches)
    log.info("    matched=%d/%d  unmatched=%d" % (
        s["matched"], s["total"], s["unmatched"]))
    log.info("    |dt| ms  mean=%.3f  p50=%.3f  p95=%.3f  max=%.3f" % (
        s["mean_ms"], s["p50_ms"], s["p95_ms"], s["max_ms"]))
    if s["warn_frames"]:
        log.info("    WARN: %d frames with |dt|>%.0fms (serial gap): %s ..." % (
            len(s["warn_frames"]), WARN_TOLERANCE_MS,
            ",".join(str(f) for f in s["warn_frames"][:12])))

    log.info("[5] sample frames (rpy: deg -> rad)")
    by_frame = {m["frame"]: m for m in matches}
    for fid in [int(x) for x in args.samples.split(",") if x.strip()]:
        m = by_frame.get(fid)
        if not m or not m["matched"]:
            log.info("    frame %d: NO MATCH" % fid)
            continue
        log.info("    frame %5d  dt=%+7.3fms | rpy=(%7.3f,%7.3f,%7.3f)deg"
              " -> (%+.4f,%+.4f,%+.4f)rad | bullet=%.2f" % (
                  fid, m["dt_ns"] / 1e6,
                  m["roll_deg"], m["pitch_deg"], m["yaw_deg"],
                  m["roll_rad"], m["pitch_rad"], m["yaw_rad"],
                  m["bullet_speed"]))

    if args.out:
        write_csv(args.out, matches)
        log.info("[6] wrote %s" % (args.out))

    if args.check:
        bad = sum(1 for m in matches
                  if m["matched"] and abs(m["dt_ns"]) > args.tolerance_ms * 1e6)
        if s["unmatched"] or bad:
            log.important("CHECK FAILED: unmatched=%d, |dt|>%.1fms: %d" % (
                s["unmatched"], args.tolerance_ms, bad))
            sys.exit(1)
        log.important("CHECK PASSED: all matched, |dt| <= %.1f ms" % args.tolerance_ms)


if __name__ == "__main__":
    main()
