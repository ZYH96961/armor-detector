# 装甲板检测节点 —— 树状模块化说明

把原来的单体 `detector_py.py` 按功能拆成一棵树。**每个节点一个 `.py` 文件**，
文件内 docstring 写清"做什么 / 为什么这么做 / 输入输出"。数据自上而下流动。

## 功能树

```
main.py                              根：流程总控
│
├── config.py                        全局参数（阈值、类别表）
│
├── image_io.py                      【读入图像】视频→BGR 帧 / 单张图
│
├── preprocess/                      【预处理】真实图像 → 网络认识的输入
│   ├── letterbox.py                 ① 等比缩放+补边：满足 640×640 且不拉伸变形
│   ├── coord_map.py                 ② 坐标映射：记录 scale/pad，可逆还原 (x-pad)/scale
│   └── to_blob.py                   ③ BGR→RGB、/255、HWC→CHW、组 NCHW（blobFromImage 一次做完）
│
├── inference/                       【网络推理】
│   └── yolo_forward.py              readNetFromONNX + forward → [1, N, 22]
│
└── postprocess/                     【后处理】22 列数字 → 装甲板（类别/颜色/置信度/4角点）
    ├── confidence.py                ① 置信度：col 8 做 sigmoid + 阈值
    ├── corner.py                    ② 4 角点：col 0~7 + 坐标还原
    ├── color.py                     ③ 颜色：col 9~12 argmax → 蓝/红（敌我识别）
    ├── classify.py                  ④ 类别：col 13~21 argmax → 装甲板类型
    ├── filter_fp.py                 过滤：剔除椅子误判（颜色响应弱）+ 地板反光（饱和度低）
    └── nms.py                       去重：同一装甲板的重叠框只留一个
```

## 数据怎么流动（一句话串起来）

```
BGR 帧
  → letterbox        得 640 画布 + scale/pad
  → to_blob          得 1×3×640×640 张量
  → forward          得 [1, 25200, 22]
  → 逐行后处理：
       col 8   → 置信度（sigmoid）      ┐
       col 0~7 → 4 角点（还原到原图）   ├→ 一个 Armor
       col 9~12→ 颜色（蓝/红）          │  （类别/颜色/置信度/4角点）
       col 13~21→类别（1~5/前哨/哨兵） ┘
  → filter_fp        去掉误判
  → nms              去掉重叠框
  → 画出绿框 + 标注
```

## 每一步的"为什么"（教学版）

### 读入图像
OpenCV 读进来是 BGR，不是 RGB。这里**故意不转**，把转换放到预处理 ③，
让每层只负责一件事。

### 预处理 ① letterbox
网络训练用的是 640×640 正方形。原图 1624×1240 直接拉伸会把装甲板压扁，
而 PnP 用固定真实尺寸（0.135×0.055 m）——形状变了，2D 角点和 3D 物点就对不上。
等比缩放+补黑边保持形状，黑边不影响卷积检测。

### 预处理 ② coord_map
网络输出的坐标在 640 画布上，必须还原回原图。公式 `(x - pad) / scale`
两步都不能少：先减 pad 回到图像内容区，再除 scale 放回去原尺寸。
把 scale/pad 打包成 `CoordMap` 对象传下去，保证缩放和还原可逆、可验证。

### 预处理 ③ to_blob
`blobFromImage` 一次做完 BGR→RGB、`/255`、HWC→CHW、加 batch 维。
四步缺一不可：通道反了颜色分类全反；不 `/255` 数值放大 255 倍；
布局不对直接报错；没有 batch 维形状不匹配。别再手写其中任何一步。

### 后处理 ① 置信度
网络给的是 logit（可正可负），不是概率，必须 sigmoid 压到 0~1 才能和阈值比。

### 后处理 ② 4 角点
装甲板在画面里是透视四边形，不是正矩形，所以用 4 个角点而非矩形框。
角点顺序固定 左上→左下→右下→右上，PnP 的物点必须按同序对应。

### 后处理 ③ 颜色
col 9~12 互斥分类，argmax 取下标。结果用于敌我识别（自瞄通常只打敌方颜色）。
额外返回响应强度，弱响应（如椅子上印的"3"字，+0.45）判为误判丢弃。

### 后处理 ④ 类别
col 13~21 共 9 类，argmax 取下标。**注意是 1-based**：模型输出 3 就代表数字"3"，
所以 `config.CLASSES` 首位放了 "bg" 占位，直接查表即可，不能当 0-based 用。

### 过滤 + NMS
- 地板反光：置信度和颜色响应都过线，但饱和度只有 35.9（装甲板 93~117），靠饱和度挡。
- NMS：一块装甲板会被重复检测出多个重叠框，按 IoU 合并只留最高置信度那个。

## 运行

把整个 `Processing_and_converting_image_information/` 目录拷进容器，在目录内执行：

```bash
cd /home/zyh/official_data/model
python3 Processing_and_converting_image_information/main.py 0526.onnx ../data/original_video.mp4 0.5 60 shots
```

> 直接在 `model/` 目录运行 `Processing_and_converting_image_information/main.py`，模型和数据用相对路径即可。
> 若希望从 `Processing_and_converting_image_information/` 目录内运行，把路径改成 `../0526.onnx` 和 `../data/original_video.mp4`。

参数依次：`<模型.onnx> <视频> [置信度阈值=0.5] [每隔N帧存图=0] [输出目录=shots] [饱和度下限=60]`

> 依赖：新版 OpenCV（opencv-python 5.1）。容器自带的 OpenCV 4.5.4 读不了 opset 19 的 ONNX。
