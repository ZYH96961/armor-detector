# -*- coding: utf-8 -*-
"""
【数学 ①】旋转表示互转：RPY ↔ 旋转矩阵 ↔ 四元数 ↔ 旋转向量。

做什么：
  rpy_to_R()        URDF rpy(roll,pitch,yaw) → 3x3 旋转矩阵（固定轴 R=Rz(y)Ry(p)Rx(r)）
  R_to_quaternion() 旋转矩阵 → ROS 四元数 [x,y,z,w]（tf2 用这个顺序）
  rvec_to_R()       cv2.solvePnP 的旋转向量 → 旋转矩阵
  quaternion_to_R() 四元数 → 旋转矩阵（自检逆用）

为什么：
  - 外参 YAML 给的是 URDF rpy，TF2 消息要的是四元数，必须转；
  - rpy 的旋转顺序错了（RzRyRx vs RxRyRz）会让相机朝向整体错，
    URDF/ROS 约定是绕固定轴 x→y→z，即 R = Rz(yaw)·Ry(pitch)·Rx(roll)。
  - OpenCV 的 rvec 是罗德里格斯旋转向量，要还原成矩阵才能和 TF 链相乘。

输入输出：见各函数 docstring。单位：角度一律 rad。
"""

import numpy as np


def rpy_to_R(roll, pitch, yaw):
    """URDF rpy(rad) → 3x3 旋转矩阵，固定轴顺序 R = Rz(yaw) Ry(pitch) Rx(roll)。"""
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def R_to_quaternion(R):
    """3x3 旋转矩阵 → ROS 四元数 [x, y, z, w]（tf2 Transform.rotation 顺序）。"""
    R = np.asarray(R, dtype=np.float64)
    tr = np.trace(R)
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2
        w = 0.25 * s
        x = (R[2, 1] - R[1, 2]) / s
        y = (R[0, 2] - R[2, 0]) / s
        z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        w = (R[2, 1] - R[1, 2]) / s
        x = 0.25 * s
        y = (R[0, 1] + R[1, 0]) / s
        z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        w = (R[0, 2] - R[2, 0]) / s
        x = (R[0, 1] + R[1, 0]) / s
        y = 0.25 * s
        z = (R[1, 2] + R[2, 1]) / s
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        w = (R[1, 0] - R[0, 1]) / s
        x = (R[0, 2] + R[2, 0]) / s
        y = (R[1, 2] + R[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=np.float64)
    return q / np.linalg.norm(q)


def quaternion_to_R(q):
    """ROS 四元数 [x,y,z,w] → 3x3 旋转矩阵（自检逆用）。"""
    x, y, z, w = np.asarray(q, dtype=np.float64)
    n = np.sqrt(x * x + y * y + z * z + w * w)
    x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def rvec_to_R(rvec):
    """cv2 罗德里格斯旋转向量 (3,) / (3,1) → 3x3 旋转矩阵。"""
    v = np.asarray(rvec, dtype=np.float64).reshape(3)
    theta = np.linalg.norm(v)
    if theta < 1e-12:
        return np.eye(3)
    k = v / theta
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(theta) * K + (1 - np.cos(theta)) * (K @ K)
