// 诊断程序：定位 dnn 崩溃发生在哪一步（兼容 OpenCV 4.5.4）
// 编译：g++ probe.cpp -o probe $(pkg-config --cflags --libs opencv4)
// 运行：./probe 0526.onnx
#include <opencv2/dnn.hpp>
#include <opencv2/imgproc.hpp>
#include <iostream>

int main(int argc, char** argv) {
    std::string model = (argc > 1) ? argv[1] : "0526.onnx";
    try {
        std::cout << "[1] loading " << model << std::endl;
        cv::dnn::Net net = cv::dnn::readNetFromONNX(model);
        std::cout << "[2] loaded, empty=" << net.empty() << std::endl;

        std::vector<std::string> outNames = net.getUnconnectedOutLayersNames();
        std::cout << "[3] output layers (" << outNames.size() << "): ";
        for (const auto& n : outNames) std::cout << n << " ";
        std::cout << std::endl;

        cv::Mat img = cv::Mat::zeros(1240, 1624, CV_8UC3);
        float scale = std::min(640.f / 1624, 640.f / 1240);
        int nw = cvRound(1624 * scale), nh = cvRound(1240 * scale);
        cv::Mat rs;
        cv::resize(img, rs, cv::Size(nw, nh));
        cv::Mat lb = cv::Mat::zeros(640, 640, CV_8UC3);
        rs.copyTo(lb(cv::Rect((640 - nw) / 2, (640 - nh) / 2, nw, nh)));
        cv::Mat blob = cv::dnn::blobFromImage(lb, 1.0 / 255, cv::Size(640, 640),
                                              cv::Scalar(), true, false);
        std::cout << "[4] blob dims=" << blob.dims << " shape=";
        for (int i = 0; i < blob.dims; ++i) std::cout << blob.size[i] << " ";
        std::cout << std::endl;

        net.setInput(blob);
        std::cout << "[5] setInput done" << std::endl;

        cv::Mat out = net.forward();
        std::cout << "[6] forward OK, dims=" << out.dims << " shape=";
        for (int i = 0; i < out.dims; ++i) std::cout << out.size[i] << " ";
        std::cout << std::endl;

        int rows = (out.dims == 3) ? out.size[1] : out.size[0];
        int cols = (out.dims == 3) ? out.size[2] : out.size[1];
        const float* d = out.ptr<float>(0);
        for (int i = 0; i < std::min(3, rows); ++i) {
            std::cout << "  row" << i << ": ";
            for (int j = 0; j < std::min(12, cols); ++j)
                std::cout << d[i * cols + j] << " ";
            std::cout << std::endl;
        }
        std::cout << "[7] all done" << std::endl;
    } catch (std::exception& e) {
        std::cout << "EXCEPTION: " << e.what() << std::endl;
    }
    return 0;
}
