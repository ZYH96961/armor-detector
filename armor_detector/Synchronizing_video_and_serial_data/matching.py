# -*- coding: utf-8 -*-
"""
阶段3 模块：matching —— 【核心】按 bag_timestamp_ns 做最近邻匹配

做什么：
  match_frame(t, times, records)：对单个视频帧时间戳，找最接近的一条串口记录。
  sync_all(video_rows, times, records)：对所有帧逐个匹配，产出原始匹配结果。
为什么：
  1. 两个 CSV 都按 bag_timestamp_ns 升序，用 bisect 定位插入点，
     只比较插入点前后两条即可，每帧 O(log M)，6180 帧 × 66976 条也很快。
  2. 备选方案是双指针 O(N+M) 在线匹配，适合视频流；离线数据用 bisect 更简单。
  3. dt_ns = 视频帧时间戳 - 串口时间戳。dt 的绝对值就是姿态的"时间误差"，
     阶段4/5 用它判断这条姿态是否可信。
  4. 没匹配到（串口数据没覆盖该时段）时 matched=False，不能瞎填一条。
输入：视频帧 [(frame, t)]、串口 times 列表与 records 列表。
输出：list[dict]，每条含 frame / video_ts_ns / serial_ts_ns / dt_ns / matched / record。
"""
from bisect import bisect_left


def match_frame(t, times, records):
    """返回 (record, dt_ns)；times 为空返回 (None, None)。"""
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
    out = []
    for frame, t in video_rows:
        rec, dt_ns = match_frame(t, times, records)
        if rec is None:
            out.append({"frame": frame, "video_ts_ns": t, "matched": False,
                        "serial_ts_ns": None, "dt_ns": None, "record": None})
        else:
            out.append({"frame": frame, "video_ts_ns": t, "matched": True,
                        "serial_ts_ns": rec["t"], "dt_ns": dt_ns, "record": rec})
    return out
