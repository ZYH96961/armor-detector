// YOLO 装甲板检测 —— 独立可编译版（不依赖 ROS2）
// 编译：g++ detector.cpp -o detector $(pkg-config --cflags --libs opencv4)
// 运行：./detector /home/zyh/official_data/model/0526.onnx \
//                  /home/zyh/official_data/data/original_video.mp4

#include <opencv2/opencv.hpp>
#include <opencv2/dnn.hpp>
#include <algorithm>
#include <array>
#include <iostream>

struct Armor {
    std::array<cv::Point2f, 4> pts;  // 左上 → 左下 → 右下 → 右上
    float conf;
    int cls;    // class_id 0~8
    int color;  // 0=蓝 1=红
};

static float sigmoid(float x) { return 1.f / (1.f + std::exp(-x)); }

// 等比缩放 + 补 0 黑边，输出 640x640；同时回传 scale / pad 供坐标还原
static cv::Mat letterbox(const cv::Mat& src, float& scale, cv::Point2f& pad,
                         int T = 640) {
    scale = std::min((float)T / src.cols, (float)T / src.rows);
    int nw = cvRound(src.cols * scale);
    int nh = cvRound(src.rows * scale);
    cv::Mat rs;
    cv::resize(src, rs, cv::Size(nw, nh), 0, 0, cv::INTER_LINEAR);
    cv::Mat out(T, T, src.type(), cv::Scalar::all(0));
    int dx = (T - nw) / 2;
    int dy = (T - nh) / 2;
    rs.copyTo(out(cv::Rect(dx, dy, nw, nh)));
    pad = cv::Point2f((float)dx, (float)dy);
    return out;
}

// 由 4 角点求外接矩形（用于 NMS 的 IoU）
static cv::Rect bboxOf(const Armor& a) {
    float x0 = a.pts[0].x, y0 = a.pts[0].y;
    float x1 = x0, y1 = y0;
    for (const auto& p : a.pts) {
        x0 = std::min(x0, p.x); y0 = std::min(y0, p.y);
        x1 = std::max(x1, p.x); y1 = std::max(y1, p.y);
    }
    return cv::Rect(cvRound(x0), cvRound(y0),
                    cvRound(x1 - x0), cvRound(y1 - y0));
}

std::vector<Armor> detect(cv::dnn::Net& net, const cv::Mat& bgr,
                          float conf_th = 0.5f, float iou_th = 0.5f) {
    float scale;
    cv::Point2f pad;
    cv::Mat lb = letterbox(bgr, scale, pad);

    // 一步完成 BGR→RGB、/255、HWC→CHW，得到 1x3x640x640
    cv::Mat blob = cv::dnn::blobFromImage(lb, 1.0 / 255, cv::Size(640, 640),
                                          cv::Scalar(), true, false);
    net.setInput(blob);
    cv::Mat out = net.forward();  // 常见形状 [1, N, 22]，也可能是 [N, 22]

    int N = (out.dims == 3) ? out.size[1] : out.size[0];
    int C = (out.dims == 3) ? out.size[2] : out.size[1];
    const float* d = out.ptr<float>(0);

    std::vector<Armor> cand;
    for (int i = 0; i < N && C >= 22; ++i) {
        const float* r = d + i * C;
        float conf = sigmoid(r[8]);          // 列 8 是 logit，必须 sigmoid
        if (conf < conf_th) continue;

        Armor a;
        a.conf = conf;
        for (int k = 0; k < 4; ++k) {
            // 先减 pad 再除 scale —— 顺序不能反
            a.pts[k] = cv::Point2f((r[2 * k] - pad.x) / scale,
                                   (r[2 * k + 1] - pad.y) / scale);
        }
        a.color = (int)(std::max_element(r + 9,  r + 13) - (r + 9));
        a.cls   = (int)(std::max_element(r + 13, r + 22) - (r + 13));
        cand.push_back(a);
    }

    // NMS：置信度降序，抑制 IoU 过高的重叠框
    std::sort(cand.begin(), cand.end(),
              [](const Armor& a, const Armor& b) { return a.conf > b.conf; });
    std::vector<Armor> res;
    for (const auto& a : cand) {
        cv::Rect ra = bboxOf(a);
        bool keep = true;
        for (const auto& b : res) {
            cv::Rect rb = bboxOf(b);
            float inter = (float)(ra & rb).area();
            float iou = inter / (ra.area() + rb.area() - inter + 1e-6f);
            if (iou > iou_th) { keep = false; break; }
        }
        if (keep) res.push_back(a);
    }
    return res;
}

int main(int argc, char** argv) {
    std::string model = (argc > 1) ? argv[1] : "0526.onnx";
    std::string source = (argc > 2) ? argv[2] : "0";
    float conf_th = (argc > 3) ? std::stof(argv[3]) : 0.5f;

    cv::dnn::Net net = cv::dnn::readNetFromONNX(model);
    if (net.empty()) {
        std::cerr << "模型加载失败: " << model << "\n";
        return 1;
    }
    net.setPreferableBackend(cv::dnn::DNN_BACKEND_OPENCV);
    net.setPreferableTarget(cv::dnn::DNN_TARGET_CPU);

    cv::VideoCapture cap;
    if (source == "0") cap.open(0);
    else cap.open(source);
    if (!cap.isOpened()) {
        std::cerr << "无法打开视频/摄像头: " << source << "\n";
        return 1;
    }

    // 验收用：每隔 save_every 帧存一张带框的图，方便逐帧核对角点
    int save_every = (argc > 4) ? std::stoi(argv[4]) : 0;
    if (save_every > 0) {
        std::string d = (argc > 5) ? argv[5] : "shots";
        system(("mkdir -p " + d).c_str());
    }

    cv::Mat frame;
    int idx = 0;
    while (cap.read(frame)) {
        std::vector<Armor> armors = detect(net, frame, conf_th);
        for (const auto& a : armors) {
            for (int k = 0; k < 4; ++k)
                cv::line(frame, a.pts[k], a.pts[(k + 1) % 4],
                         cv::Scalar(0, 255, 0), 2);
            // 验收要看置信度，直接画在框上：类别/颜色/置信度%
            char label[64];
            snprintf(label, sizeof(label), "%d/%d %.0f%%",
                     a.cls, a.color, a.conf * 100.f);
            cv::putText(frame, label, a.pts[0], cv::FONT_HERSHEY_SIMPLEX, 0.6,
                        cv::Scalar(0, 0, 255), 2);
        }
        if (save_every > 0 && idx % save_every == 0) {
            std::string d = (argc > 5) ? argv[5] : "shots";
            cv::imwrite(d + "/frame_" + std::to_string(idx) + ".jpg", frame);
        }
        cv::imshow("armor detector", frame);
        std::cout << "frame " << idx++ << ": " << armors.size() << " armors\n";
        if (cv::waitKey(1) == 27) break;
    }
    return 0;
}
