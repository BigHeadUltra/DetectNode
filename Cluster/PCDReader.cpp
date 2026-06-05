#include "PCDReader.h"
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <algorithm>
#include <filesystem>
#include <iostream>

namespace fs = std::filesystem;

std::vector<Point3D> PCDReader::read(const std::string& filepath) {
    std::ifstream ifs(filepath);
    if (!ifs.is_open()) {
        throw std::runtime_error("PCDReader: 无法打开文件: " + filepath);
    }

    std::vector<Point3D> points;
    std::string line;
    int expected_points = 0;
    bool data_section_reached = false;

    // 解析 header
    while (std::getline(ifs, line)) {
        if (line.empty()) continue;

        std::istringstream iss(line);
        std::string token;
        iss >> token;

        if (token == "POINTS") {
            if (!(iss >> expected_points)) {
                // 防御性编程：POINTS后面不是有效数字
                throw std::runtime_error("PCDReader: POINTS值解析失败: " + filepath);
            }
            points.reserve(expected_points);
        } else if (token == "DATA") {
            std::string format;
            iss >> format;
            if (format != "ascii") {
                throw std::runtime_error(
                    "PCDReader: 仅支持 ASCII 格式，当前格式: " + format);
            }
            data_section_reached = true;
            break;
        }
    }

    if (!data_section_reached) {
        throw std::runtime_error("PCDReader: 未找到 DATA ascii 标记: " + filepath);
    }

    // 解析点数据
    int skipped_lines = 0;
    while (std::getline(ifs, line)) {
        if (line.empty()) continue;

        std::istringstream iss(line);
        Point3D p;
        if (!(iss >> p.x >> p.y >> p.z)) {
            skipped_lines++;
            continue;  // 跳过无法解析的行
        }
        points.push_back(p);
    }
    
    // 记录跳过的损坏数据行数
    if (skipped_lines > 0) {
        std::cerr << "[PCDReader] 警告: 跳过了 " << skipped_lines << " 行损坏数据: " << filepath << std::endl;
    }

    return points;
}

std::vector<std::vector<Point3D>> PCDReader::read_directory(
    const std::string& dir_path, int max_files)
{
    if (!fs::exists(dir_path) || !fs::is_directory(dir_path)) {
        throw std::runtime_error("PCDReader: 目录不存在: " + dir_path);
    }

    // 收集所有 .pcd 文件路径
    std::vector<std::string> pcd_files;
    for (const auto& entry : fs::directory_iterator(dir_path)) {
        if (entry.is_regular_file() &&
            entry.path().extension().string() == ".pcd") {
            pcd_files.push_back(entry.path().string());
        }
    }

    // 按文件名字典序排序
    std::sort(pcd_files.begin(), pcd_files.end());

    // 限制数量
    if (max_files > 0 && static_cast<int>(pcd_files.size()) > max_files) {
        pcd_files.resize(max_files);
    }

    // 逐文件读取（单文件失败不中断整个目录读取）
    std::vector<std::vector<Point3D>> frames;
    frames.reserve(pcd_files.size());
    for (const auto& file : pcd_files) {
        try {
            frames.push_back(read(file));
        } catch (const std::exception& e) {
            std::cerr << "[PCDReader] 文件读取失败，跳过: " << file << " - " << e.what() << std::endl;
            // 添加空帧以保持帧索引一致性
            frames.push_back({});
        }
    }

    return frames;
}
