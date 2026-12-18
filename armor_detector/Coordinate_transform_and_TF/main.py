
from phase_log import get_logger, STAGE_TF  # noqa: E402
log = get_logger(STAGE_TF, "main")

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
主程序（树状结构的根）——阶段 5：坐标系转换与 TF 发布。

目录树（每个节点对应一个 .py 文件）：
    main.py                        根：流程总控 + CLI
    ├── config.py                  参数 / 路径探测 / YAML & CSV 读取
    ├── frame_math/                【数学基元】
    │   ├── rotation.py            ① RPY/旋转向量/四元数互转
    │   └── transform.py           ② 4x4 齐次变换 make/compose/invert/apply
    ├── extrinsics/                【外参】
    │   └── load.py                ③ 读 camera_extrinsics.yaml 两段变换
    ├── tf_tree/                   【TF 树】
    │   ├── build.py               ④ 构建 base→camera→optical 链 + tf2_echo 风格打印
    │   └── static_msg.py          ⑤ 导出 TFMessage JSON + publish_tf.sh
    ├── target_transform/          【目标位姿】
    │   └── to_base.py             ⑥ PnP 相机系位姿 → base_link（可选云台姿态）
    ├── output/                    【输出】
    │   └── export.py              ⑦ target_base.csv + 验收打印
    ├── ros2_node/                 【ROS2 备用】
    │   └── static_tf_publisher.py ⑧ ROS2 容器里发布 /tf_static 的节点
    └── selftest.py                ⑨ 旋转/四元数/光轴/链自检

运行（在 model/ 或 armor_detector/ 目录）：
    python3 Coordinate_transform_and_TF/main.py --selftest
    python3 Coordinate_transform_and_TF/main.py
    python3 Coordinate_transform_and_TF/main.py --use-gimbal-pose

产出：tf_static.json、publish_tf.sh、target_base.csv、target_tf.json
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # 绝对导入根

from config import (find_config_dir, resolve_input, build_parser,
                    read_csv)
from extrinsics.load import load_extrinsics
from tf_tree.build import build_chain, print_tree
from tf_tree.static_msg import (to_tf_message, targets_to_tf_message,
                                write_static, write_target_tf)
from target_transform.to_base import load_gimbal, transform_targets
from output.export import write_targets, acceptance
import selftest as selftest_mod


def main():
    ap = build_parser()
    args = ap.parse_args()
    config_dir = os.path.abspath(args.config_dir) if args.config_dir else find_config_dir()

    # ① 外参 → ② TF 链
    extr = load_extrinsics(config_dir, args.extrinsics)
    chain = build_chain(extr)

    if args.selftest:
        selftest_mod.run(extr, chain)
        return

    print_tree(chain)

    # ③ 目标位姿转换（阶段 4 结果 → base_link）
    pnp_path = resolve_input(args.pnp_csv)
    pnp_rows = read_csv(pnp_path)
    gimbal = None
    if args.use_gimbal_pose:
        gimbal = load_gimbal(resolve_input(args.pose_csv))
        log.info("[信息] 已启用串口云台姿态合成（base→camera_link 随姿态旋转）")
    else:
        log.info("[信息] 固定 TF 约定（题面/URDF 默认，不随串口姿态转动）")
    targets = transform_targets(pnp_rows, chain, gimbal,
                                args.use_gimbal_pose, extr)

    # ④ 导出：静态 TF + 目标位姿 TF + 结果 CSV
    tf_msgs = to_tf_message(chain)
    tgt_tf_msgs = targets_to_tf_message(targets)
    out_tf = os.path.join(os.getcwd(), args.tf_json)
    out_sh = os.path.join(os.getcwd(), "publish_tf.sh")
    out_target_tf = os.path.join(os.getcwd(), args.target_tf_json)
    write_static(tf_msgs, out_tf, out_sh, tgt_tf_msgs, out_target_tf)
    write_target_tf(tgt_tf_msgs, out_target_tf)

    write_targets(targets, args.out_csv)
    acceptance(targets, pnp_rows)


if __name__ == "__main__":
    main()
