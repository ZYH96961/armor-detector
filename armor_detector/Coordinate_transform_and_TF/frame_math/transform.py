# -*- coding: utf-8 -*-
"""
【数学 ②】4x4 齐次变换 SE(3)：构造 / 复合 / 求逆 / 作用于点。

做什么：
  make_transform(R, t)  旋转+平移 → 4x4 齐次矩阵 T
  compose(T1, T2)       T1∘T2（先 T2 后 T1；用于 A←B←C 链式相乘）
  invert(T)             齐次变换求逆
  transform_point(T, p) 把点 p 从子系转到父系：p_parent = R@p_child + t

为什么：
  TF 链本质是一串 4x4 矩阵相乘。用齐次矩阵统一表达旋转和平移，
  链式复合、求逆（子←父 反解）都变成一次矩阵运算，不易写错顺序。
  约定：T[a][b] 表示 "b 系中的点转到 a 系"，即 a←b。

输入输出：见各函数 docstring。
"""

import numpy as np


def make_transform(R, t):
    """(3x3 R, 3 t) → 4x4 齐次变换（a←b）。"""
    R = np.asarray(R, dtype=np.float64).reshape(3, 3)
    t = np.asarray(t, dtype=np.float64).reshape(3, 1)
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3:4] = t
    return T


def compose(T1, T2):
    """复合 T1∘T2：a←b←c = T_ab @ T_bc（先作用 T_bc，再 T_ab）。"""
    return np.asarray(T1, dtype=np.float64) @ np.asarray(T2, dtype=np.float64)


def invert(T):
    """齐次变换求逆：T_ab → T_ba。"""
    T = np.asarray(T, dtype=np.float64)
    R = T[:3, :3]
    t = T[:3, 3]
    return make_transform(R.T, -R.T @ t)


def transform_point(T, p):
    """把点（3,) 或 (3,N) 从子系转到父系。"""
    T = np.asarray(T, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    single = (p.ndim == 1)
    P = p.reshape(3, -1)
    out = T[:3, :3] @ P + T[:3, 3:4]
    return out.ravel() if single else out
