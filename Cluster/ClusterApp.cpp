#include "DetectConfig.h"
#include "DBSCAN.h"
#include "PCDReader.h"
#include <iostream>
#include <string>
#include <filesystem>

namespace fs = std::filesystem;

struct AppArgs {
    std::string input;
    double eps = detect::config::DEFAULT_EPS;
    int min_pts = detect::config::DEFAULT_MIN_PTS;
    bool batch = false;
};

static AppArgs parse_args(int argc, char* argv[]) {
    AppArgs args;
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if (arg == "--input" && i + 1 < argc) {
            args.input = argv[++i];
        } else if (arg == "--eps" && i + 1 < argc) {
            args.eps = std::stod(argv[++i]);
        } else if (arg == "--min-pts" && i + 1 < argc) {
            args.min_pts = std::stoi(argv[++i]);
        } else if (arg == "--batch") {
            args.batch = true;
        }
    }
    return args;
}

static void print_usage() {
    std::cout << "用法: cluster_app --input <path> [选项]\n"
              << "选项:\n"
              << "  --input <path>   PCD 文件路径或目录路径\n"
              << "  --eps <float>    邻域半径（默认 " << detect::config::DEFAULT_EPS << "）\n"
              << "  --min-pts <int>  最小邻域点数（默认 " << detect::config::DEFAULT_MIN_PTS << "）\n"
              << "  --batch          批量处理目录中所有 PCD 文件\n";
}

static void cluster_and_print(const std::vector<Point3D>& points,
                               double eps, int min_pts,
                               const std::string& label) {
    DBSCAN dbscan(eps, min_pts);
    auto centroids = dbscan.run(points);

    std::cout << "[" << label << "] 输入点数: " << points.size()
              << ", 检测到 " << centroids.size() << " 个簇:\n";

    for (size_t i = 0; i < centroids.size(); ++i) {
        const auto& c = centroids[i];
        std::cout << "  簇 " << i << ": 质心=(" << c.x << ", " << c.y << ", " << c.z
                  << "), member_count=" << c.member_count << "\n";
    }
    std::cout << "\n";
}

int main(int argc, char* argv[]) {
    auto args = parse_args(argc, argv);

    if (args.input.empty()) {
        print_usage();
        return 1;
    }

    try {
        if (args.batch || fs::is_directory(args.input)) {
            // 批量模式：读取目录下所有 PCD
            auto frames = PCDReader::read_directory(args.input);
            std::cout << "批量模式: 读取到 " << frames.size() << " 帧\n\n";
            for (size_t i = 0; i < frames.size(); ++i) {
                char label[64];
                std::snprintf(label, sizeof(label), "frame_%04zu", i);
                cluster_and_print(frames[i], args.eps, args.min_pts, label);
            }
        } else {
            // 单文件模式
            auto points = PCDReader::read(args.input);
            cluster_and_print(points, args.eps, args.min_pts, fs::path(args.input).filename().string());
        }
    } catch (const std::exception& e) {
        std::cerr << "错误: " << e.what() << "\n";
        return 1;
    }

    return 0;
}
