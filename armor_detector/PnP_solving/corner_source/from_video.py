
from phase_log import get_logger, STAGE_PNP  # noqa: E402
log = get_logger(STAGE_PNP, "corner_source.from_video")

# -*- coding: utf-8 -*-
"""
【角点来源 ②-A】从视频逐帧检测拿角点。

做什么：
  加载 ONNX、打开视频，对指定帧做检测，逐帧产出 (帧号, 图像, 装甲板列表)。
  装甲板四元组为 (pts4x2, conf, cls, color)，pts 已是视频原图坐标。

为什么：
  把"取角点"和"解 PnP"分开：本模块只负责角点来源，解算交给 solve/reprojection，
  这样换角点来源（改成离线 CSV）时，解算链路一行不用动。

输入输出：
  iter_detections(model, video, frames, conf_th, sat_min, detect_fn)
    -> yield (idx:int, frame_bgr, armors:list)
"""

import cv2


def iter_detections(model, video, frames, conf_th, sat_min, detect_fn):
    """逐帧产出 (帧号, BGR 图, armors)；调用方负责 release/收尾。"""
    net = cv2.dnn.readNetFromONNX(model)
    if net.empty():
        raise RuntimeError("ONNX 加载失败: %s" % model)
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise RuntimeError("视频打不开: %s" % video)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    log.info("[信息] 视频分辨率 %dx%d，共 %d 帧" % (w, h, total))

    try:
        for idx in frames:
            if idx < 0 or idx >= total:
                log.important("[跳过] 帧号 %d 超出范围" % idx)
                continue
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                log.important("[跳过] 帧 %d 读取失败" % idx)
                continue
            armors = detect_fn(net, frame, conf_th=conf_th, sat_min=sat_min)
            yield idx, frame, armors
    finally:
        cap.release()
