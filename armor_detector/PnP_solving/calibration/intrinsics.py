# -*- coding: utf-8 -*-
"""
【标定 ①】相机内参 K/D 读取 + 分辨率换算（坑 1）。

做什么：
  load_intrinsics() 从 camera_intrinsics_<lens>.yaml 读出 3x3 的 K 和 1x5 的 D，
  并带回标定分辨率；adapt_intrinsics() 把 K 换算到视频分辨率。

为什么：
  内参标定在 1440x1080，视频却是 1624x1240。检测角点是视频像素坐标，
  直接拿标定 K 投影会整体错位几十~几百像素。scale 模式把 fx/cx 乘宽比、
  fy/cy 乘高比；crop 模式只平移主点；raw 不换算（仅当内参已匹配视频时用）。

输入输出：
  load_intrinsics(config_dir, lens) -> (K 3x3 np.float64, D 1x5, (标定宽, 标定高))
  adapt_intrinsics(K, D, calib_wh, video_wh, mode) -> (K', D')
"""

import os
from config import read_yaml


def load_intrinsics(config_dir, lens="6mm"):
    """读 camera_intrinsics_<lens>.yaml → (K, D, (标定宽, 标定高))"""
    import numpy as np
    d = read_yaml(os.path.join(config_dir, "camera_intrinsics_%s.yaml" % lens))
    K = np.array(d["camera_matrix"]["data"], dtype=np.float64).reshape(3, 3)
    D = np.array(d["distortion_coefficients"]["data"], dtype=np.float64).reshape(-1)
    wh = (int(d["image_width"]), int(d["image_height"]))
    return K, D, wh


def adapt_intrinsics(K, D, calib_wh, video_wh, mode="scale"):
    """把标定分辨率下的 K/D 换算到视频分辨率。mode: scale / crop / raw"""
    import numpy as np
    K2 = K.copy()
    sw, sh = calib_wh
    dw, dh = video_wh
    if mode == "scale":
        sx, sy = dw / float(sw), dh / float(sh)
        K2[0, 0] *= sx
        K2[0, 2] *= sx
        K2[1, 1] *= sy
        K2[1, 2] *= sy
    elif mode == "crop":
        K2[0, 2] += (dw - sw) / 2.0
        K2[1, 2] += (dh - sh) / 2.0
    elif mode == "raw":
        pass
    else:
        raise ValueError("未知 intrinsics mode: %s" % mode)
    return K2, np.array(D, dtype=np.float64).copy()
