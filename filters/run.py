# -*- coding: utf-8 -*-
"""
滤波插件系统 · 统一调用入口。

用法：
  python run.py --list                         列出所有可用插件
  python run.py --input <CSV> --output <CSV>   按 config.json 滤波，输出新 CSV
  python run.py --input <CSV> --config <JSON>  指定其它配置
  python run.py --demo                         用内置合成数据演示（无需外部文件）

工作机制：
  1. 导入 plugins 包 → 自动发现并注册所有滤波插件
  2. 读 config.json → 对每个字段，取 enabled 的条目按 order 排序
  3. 逐个实例化插件、串联调用（上一个的输出作为下一个的输入）
  4. 把滤波结果写回 CSV：原字段保留，新增 <字段>_filtered 列

这样"是否调用某插件"完全由 JSON 决定，业务代码零改动。
"""

import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import plugins  # noqa: E402  触发插件自动发现
from base import get_filter, list_filters  # noqa: E402


def load_config(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_pipelines(cfg):
    """把 config 转成 {字段名: [Filter实例, ...]}（只含 enabled，按 order 排序）。"""
    result = {}
    for field in cfg.get("fields", []):
        name = field["name"]
        active = [item for item in field.get("pipeline", []) if item.get("enabled", False)]
        active.sort(key=lambda x: x.get("order", 99))
        filters = [get_filter(item["plugin"], **item.get("params", {})) for item in active]
        result[name] = filters
    return result


def apply_pipelines(pipelines, rows, cfg):
    """对 CSV 行字典列表应用滤波，返回新增列映射 {字段名: [滤波值,...]}。"""
    default_dt = float(cfg.get("default_dt", 1.0))
    out_cols = {}
    for name, filters in pipelines.items():
        if not filters:
            continue
        # 提取该字段序列（跳过缺失）
        values = []
        for r in rows:
            v = r.get(name, "")
            values.append(float(v) if v not in ("", None) else None)
        # 用真实时间列（若有）计算 dt，否则用默认
        dts = []
        if "video_ts_ns" in rows[0]:
            ts = [int(r["video_ts_ns"]) for r in rows]
            for i in range(len(ts)):
                dts.append((ts[i] - ts[i - 1]) / 1e9 if i > 0 else default_dt)
        else:
            dts = [default_dt] * len(rows)
        # 串联滤波
        cur = values
        for flt in filters:
            cur = flt.apply_sequence(cur, dts)
        out_cols[name] = cur
    return out_cols


def run(input_path, output_path, config_path):
    cfg = load_config(config_path)
    pipelines = build_pipelines(cfg)
    with open(input_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("输入 CSV 为空: %s" % input_path)
    out_cols = apply_pipelines(pipelines, rows, cfg)

    # 写回：保留原列，追加 *_filtered 列
    fieldnames = list(rows[0].keys())
    for name in out_cols:
        fieldnames.append(name + "_filtered")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for i, r in enumerate(rows):
            for name, vals in out_cols.items():
                v = vals[i]
                r[name + "_filtered"] = "" if v is None else "%.6f" % v
            w.writerow(r)

    print("[完成] 输入: %s (%d 行)" % (input_path, len(rows)))
    print("       输出: %s" % output_path)
    for name, filters in pipelines.items():
        chain = " -> ".join(f.describe() for f in filters) if filters else "(未启用)"
        print("       字段 %-12s 管线: %s" % (name, chain))
    return output_path


def demo():
    """内置合成数据演示：正弦+噪声，直观看到滤波效果。"""
    import math
    import random
    random.seed(42)
    rows = []
    for i in range(200):
        true = 10 * math.sin(i * 0.08)
        noisy = true + random.gauss(0, 1.5)
        rows.append({"frame": str(i), "value": "%.6f" % noisy,
                     "video_ts_ns": str(i * 22_900_000)})
    tmp_in = os.path.join(HERE, "output", "demo_input.csv")
    os.makedirs(os.path.dirname(tmp_in), exist_ok=True)
    with open(tmp_in, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["frame", "value", "video_ts_ns"])
        w.writeheader()
        w.writerows(rows)
    # 临时配置：对 value 字段用四个插件各跑一次（逐个演示）
    cfg = {"default_dt": 0.0229, "fields": []}
    outputs = {}
    for plugin, params in [("ema", {"alpha": 0.3}),
                           ("moving_average", {"window": 7}),
                           ("lowpass", {"rc": 0.08}),
                           ("kalman", {"q": 0.01, "r": 0.5})]:
        cfg["fields"] = [{"name": "value", "pipeline": [
            {"plugin": plugin, "enabled": True, "order": 1, "params": params}]}]
        cfg_path = os.path.join(HERE, "output", "_demo_cfg.json")
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        out = os.path.join(HERE, "output", "demo_%s.csv" % plugin)
        run(tmp_in, out, cfg_path)
        outputs[plugin] = out
    return outputs


def main():
    ap = argparse.ArgumentParser(description="JSON 配置驱动的滤波插件系统")
    ap.add_argument("--list", action="store_true", help="列出所有可用插件")
    ap.add_argument("--input", help="输入 CSV 路径")
    ap.add_argument("--output", help="输出 CSV 路径")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"),
                    help="配置文件路径（默认 config.json）")
    ap.add_argument("--demo", action="store_true", help="用内置合成数据演示")
    args = ap.parse_args()

    if args.list:
        print("可用滤波插件：")
        for f in list_filters():
            print("  %-16s %s  参数默认: %s" % (f["name"], f["description"], f["params"]))
        return

    if args.demo:
        demo()
        return

    if not args.input or not args.output:
        ap.error("需要 --input 和 --output（或用 --demo / --list）")
    run(args.input, args.output, args.config)


if __name__ == "__main__":
    main()
