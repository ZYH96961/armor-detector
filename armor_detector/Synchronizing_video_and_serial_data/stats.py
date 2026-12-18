# -*- coding: utf-8 -*-
"""
阶段3 模块：stats —— 【验收】时间误差统计 + 空档帧定位

做什么：
  统计 |dt| 的均值 / 中位数 / p95 / 最大值，并列出超过 5ms 的帧号。
为什么：
  验收要求是"时间差在合理范围"，光看抽样帧不够，必须给全局分布。
  实测正常帧 p95 只有 1.768ms，而 frame 6057~6061 附近有一段 113.8ms
  的真实串口空档，导致最大误差 55.4ms。把这两类帧分开报：
    - 绝大多数帧证明同步算法正确；
    - 空档帧是数据本身缺口，其姿态是旧值，阶段4/5 应按 dt_ns 标记或跳过。
输入：pose.attach_pose() 的输出。
输出：统计字典（含 matched / unmatched / mean_ms / p50_ms / p95_ms / max_ms / warn_frames）。
"""
from config import WARN_TOLERANCE_MS


def percentile(vals, p):
    s = sorted(vals)
    if not s:
        return float("nan")
    k = min(len(s) - 1, int(round((len(s) - 1) * p)))
    return s[k]


def summarize(matches):
    abs_dt = [abs(m["dt_ns"]) for m in matches if m["matched"]]
    warn_frames = [m["frame"] for m in matches
                   if m["matched"] and abs(m["dt_ns"]) > WARN_TOLERANCE_MS * 1e6]
    return {
        "total": len(matches),
        "matched": len(abs_dt),
        "unmatched": sum(1 for m in matches if not m["matched"]),
        "mean_ms": (sum(abs_dt) / len(abs_dt) / 1e6) if abs_dt else float("nan"),
        "p50_ms": percentile(abs_dt, 0.5) / 1e6 if abs_dt else float("nan"),
        "p95_ms": percentile(abs_dt, 0.95) / 1e6 if abs_dt else float("nan"),
        "max_ms": max(abs_dt) / 1e6 if abs_dt else float("nan"),
        "warn_frames": warn_frames,
    }
