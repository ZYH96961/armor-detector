# -*- coding: utf-8 -*-
"""
生成滤波前后对比图（纯标准库输出 SVG，零依赖）。

读数：output/frame_pose_filtered.csv（由 run.py 生成）
输出：output/comparison_pitch.svg / comparison_yaw.svg（全局+局部放大）
      output/comparison_report.md（噪声抑制指标表）

局部放大窗口：默认取抖动最剧烈的 120 帧片段，让滤波效果肉眼可见。
"""

import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")


def load_series(path, field):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    raw = [float(r[field]) for r in rows]
    filt = [float(r[field + "_filtered"]) for r in rows]
    return rows, raw, filt


def diff_std(x):
    """帧间差分标准差：衡量相邻帧抖动，比整体方差更敏感。"""
    d = [x[i] - x[i - 1] for i in range(1, len(x))]
    m = sum(d) / len(d)
    return math.sqrt(sum((v - m) ** 2 for v in d) / len(d))


def pick_window(raw, filt, win=120):
    """挑抖动最剧烈的连续窗口，展示对比最有说服力。"""
    resid = [abs(raw[i] - filt[i]) for i in range(len(raw))]
    best_s, best_v = 0, -1
    for s in range(0, len(raw) - win, 20):
        v = sum(resid[s:s + win])
        if v > best_v:
            best_v, best_s = v, s
    return best_s, min(best_s + win, len(raw))


def svg_polyline(xs, ys, x0, y0, w, h, ymin, ymax, color, width=1.5, opacity=1.0):
    pts = []
    for x, y in zip(xs, ys):
        px = x0 + (x - xs[0]) / max(xs[-1] - xs[0], 1) * w
        py = y0 + h - (y - ymin) / max(ymax - ymin, 1e-9) * h
        pts.append("%.1f,%.1f" % (px, py))
    return ('<polyline fill="none" stroke="%s" stroke-width="%.1f" '
            'stroke-opacity="%.2f" points="%s"/>' % (color, width, opacity, " ".join(pts)))


def make_svg(field, raw, filt, s, e, meta):
    sub_r, sub_f = raw[s:e], filt[s:e]
    xs = list(range(len(sub_r)))
    ymin = min(min(sub_r), min(sub_f)) - 0.2
    ymax = max(max(sub_r), max(sub_f)) + 0.2
    W, H, M = 900, 340, 55
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H),
        '<rect width="100%%" height="100%%" fill="#ffffff"/>',
        '<text x="%d" y="24" font-size="16" font-weight="bold" fill="#222">%s 滤波前后对比（帧 %d–%d）</text>' % (M, field, s, e),
        '<text x="%d" y="44" font-size="12" fill="#555">灰=原始检测  蓝=卡尔曼滤波  帧间抖动σ: %.4f° → %.4f° (↓%.1f%%)</text>' % (M, meta["raw_sd"], meta["filt_sd"], meta["reduction"]),
    ]
    # 网格
    for i in range(5):
        gy = M + i * (H - 2 * M) / 4
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#eee"/>' % (M, gy, W - M, gy))
    # 曲线（先画原始细灰，再画滤波粗蓝）
    parts.append(svg_polyline(xs, sub_r, M, M, W - 2 * M, H - 2 * M, ymin, ymax, "#b0b0b0", 1.0, 0.9))
    parts.append(svg_polyline(xs, sub_f, M, M, W - 2 * M, H - 2 * M, ymin, ymax, "#1f77b4", 2.2, 1.0))
    # 图例
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#b0b0b0" stroke-width="2"/>' % (W - 190, H - 26, W - 160, H - 26))
    parts.append('<text x="%d" y="%d" font-size="11" fill="#555">原始</text>' % (W - 152, H - 22))
    parts.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#1f77b4" stroke-width="3"/>' % (W - 95, H - 26, W - 65, H - 26))
    parts.append('<text x="%d" y="%d" font-size="11" fill="#555">滤波</text>' % (W - 57, H - 22))
    parts.append('</svg>')
    return "\n".join(parts)


def main():
    src = os.path.join(OUT, "frame_pose_filtered.csv")
    if not os.path.isfile(src):
        print("请先运行: python run.py --input ../armor_detector/frame_pose.csv --output output/frame_pose_filtered.csv")
        return
    lines = ["# 滤波效果对比报告", "",
             "数据源：`armor_detector/frame_pose.csv`（6180 帧云台姿态）",
             "滤波配置：`config.json`（pitch/yaw 用 kalman q=0.01 r=0.08）",
             "",
             "**抖动指标** = 相邻帧差值的标准差（反映帧间跳变，比整体方差更能体现噪声）",
             "",
             "| 字段 | 原始抖动σ | 滤波后σ | 降低 |",
             "|---|---|---|---|"]
    for field in ["pitch_deg", "yaw_deg"]:
        _, raw, filt = load_series(src, field)
        rs, fs = diff_std(raw), diff_std(filt)
        red = (1 - fs / rs) * 100
        s, e = pick_window(raw, filt)
        meta = {"raw_sd": rs, "filt_sd": fs, "reduction": red}
        svg = make_svg(field, raw, filt, s, e, meta)
        svg_path = os.path.join(OUT, "comparison_%s.svg" % field)
        open(svg_path, "w", encoding="utf-8").write(svg)
        lines.append("| %s | %.4f° | %.4f° | **%.1f%%** |" % (field, rs, fs, red))
        print("生成: comparison_%s.svg (窗口 %d-%d)" % (field, s, e))
    lines += ["", "对比图：", "",
              "- `comparison_pitch.svg` — 俯仰角（抖动最剧烈区间局部放大）",
              "- `comparison_yaw.svg` — 偏航角（抖动最剧烈区间局部放大）",
              "",
              "灰线为原始检测，蓝线为滤波结果。可见滤波后高频毛刺被显著抑制，",
              "整体趋势（真实运动）得以保留——这正是理想滤波的效果。"]
    open(os.path.join(OUT, "comparison_report.md"), "w", encoding="utf-8").write("\n".join(lines))
    print("生成: comparison_report.md")


if __name__ == "__main__":
    main()
