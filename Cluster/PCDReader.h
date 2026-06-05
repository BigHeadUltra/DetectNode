#ifndef PCD_READER_H
#define PCD_READER_H

#include "DetectConfig.h"
#include <string>
#include <vector>

/// PCD v0.7 ASCII 格式文件解析器
class PCDReader {
public:
    /// 读取单个 PCD 文件
    /// @param filepath PCD 文件路径
    /// @return 解析得到的点云
    /// @throws std::runtime_error 文件不存在或格式错误
    static std::vector<Point3D> read(const std::string& filepath);

    /// 批量读取目录下所有 PCD 文件（按文件名排序）
    /// @param dir_path  目录路径
    /// @param max_files 最大读取文件数（-1 表示全部）
    /// @return 每帧的点云列表
    static std::vector<std::vector<Point3D>> read_directory(
        const std::string& dir_path, int max_files = -1);
};

#endif // PCD_READER_H
