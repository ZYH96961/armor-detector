# 诊断 ONNX 的 opset 和算子，并尝试降级到 opset 13（OpenCV 4.5.4 能读懂的版本）
# 在容器里运行：python3 inspect_and_downgrade.py
import onnx
from collections import Counter

def main():
    m = onnx.load("0526.onnx")

    print("=== opset ===")
    for oi in m.opset_import:
        print("  domain=%r version=%d" % (oi.domain, oi.version))
    print("ir_version =", m.ir_version)

    ops = Counter(n.op_type for n in m.graph.node)
    print("=== operators ===")
    for op, count in ops.most_common():
        print("  %-20s %d" % (op, count))

    print("=== input/output ===")
    for x in m.graph.input:
        print("  in :", x.name)
    for x in m.graph.output:
        print("  out:", x.name)

    print("=== try downgrade to opset 13 ===")
    try:
        from onnx import version_converter
        m13 = version_converter.convert_version(m, 13)
        onnx.save(m13, "0526_op13.onnx")
        print("SAVED 0526_op13.onnx")
    except Exception as e:
        print("DOWNGRADE FAILED:", type(e).__name__, e)


if __name__ == "__main__":
    main()
