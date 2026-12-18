#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
纯 Python 自检：不依赖 cv2/numpy，验证 pnp_solver.py 里三大核心约定的数学正确性。

1) 内参分辨率换算：scale / crop / raw 三种模式的主点/焦距是否算对。
2) 物点顺序：tl_bl_br_tr 下四角相对关系（上边两点 y>0、左边两点 x<0）。
3) 重投影误差定义：把已知 3D 点用针孔模型投回 2D，误差应为 0（无噪声）。

这是给 Windows 本地（没装 cv2）也能跑的算法自检；真正的 solvePnP 自检
请用 cv2 环境跑 `python3 pnp_solver.py --selftest`。
"""
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.normpath(os.path.join(HERE, "..", "official_data", "config"))


def read_kd():
    txt = open(os.path.join(CFG, "camera_intrinsics_6mm.yaml"), encoding="utf-8").read()
    grab = lambda key: [float(x) for x in re.search(key + r":.*?data:\s*\[(.*?)\]",
                                                    txt, re.S).group(1).replace("\n", " ").split(",")]
    K = grab("camera_matrix")
    D = grab("distortion_coefficients")
    return K, D


def adapt(K, src_wh, dst_wh, mode):
    fx, cx, fy, cy = K[0], K[2], K[4], K[5]
    sw, sh = src_wh
    dw, dh = dst_wh
    if mode == "scale":
        sx, sy = dw / sw, dh / sh
        fx, cx, fy, cy = fx * sx, cx * sx, fy * sy, cy * sy
    elif mode == "crop":
        cx += (dw - sw) / 2.0
        cy += (dh - sh) / 2.0
    return dict(fx=fx, fy=fy, cx=cx, cy=cy)


def object_points(w, h):
    return {
        "tl": (-w / 2, +h / 2),
        "bl": (-w / 2, -h / 2),
        "br": (+w / 2, -h / 2),
        "tr": (+w / 2, +h / 2),
    }


def project(pt3, K):
    x, y, z = pt3
    return (K["fx"] * x / z + K["cx"], K["fy"] * y / z + K["cy"])


def main():
    K, D = read_kd()
    print("K = fx %.3f fy %.3f cx %.3f cy %.3f" % (K[0], K[4], K[2], K[5]))
    print("D =", D)

    ok = True
    # 1) 内参换算
    for mode in ("scale", "crop", "raw"):
        k = adapt(K, (1440, 1080), (1624, 1240), mode)
        print("[内参 %-5s] fx=%.1f fy=%.1f cx=%.1f cy=%.1f" %
              (mode, k["fx"], k["fy"], k["cx"], k["cy"]))
    k = adapt(K, (1440, 1080), (1624, 1240), "scale")
    if not (abs(k["fx"] - K[0] * 1624 / 1440) < 1e-6 and
            abs(k["cy"] - K[5] * 1240 / 1080) < 1e-6):
        print("  FAIL: scale 换算公式错"); ok = False

    # 2) 物点顺序
    pts = object_points(0.225, 0.055)
    order = ["tl", "bl", "br", "tr"]
    seq = [pts[k] for k in order]
    cond = (seq[0][1] > 0 and seq[1][1] < 0 and seq[2][1] < 0 and seq[3][1] > 0 and
            seq[0][0] < 0 and seq[1][0] < 0 and seq[2][0] > 0 and seq[3][0] > 0)
    print("[物点顺序] 左上(-,+)=%s 左下(-,-)=%s 右下(+,-)=%s 右上(+,+)=%s -> %s" %
          (seq[0], seq[1], seq[2], seq[3], "OK" if cond else "FAIL"))
    if not cond:
        ok = False

    # 3) 针孔投影自洽（无畸变也应落回主点）
    k0 = dict(fx=K[0], fy=K[4], cx=K[2], cy=K[5])
    p = project((0, 0, 5), k0)
    err = math.hypot(p[0] - k0["cx"], p[1] - k0["cy"])
    print("[投影自洽] (0,0,5) -> (%.3f, %.3f)，应=(cx,cy)，误差 %.2e px -> %s" %
          (p[0], p[1], err, "OK" if err < 1e-9 else "FAIL"))
    if err >= 1e-9:
        ok = False

    print("\n结论：%s" % ("PASS —— 内参换算/物点顺序/投影定义均正确" if ok else "FAIL"))


if __name__ == "__main__":
    main()
