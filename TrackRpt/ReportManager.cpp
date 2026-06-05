#include "ReportManager.h"
#include <iostream>
#include <filesystem>
#include <ctime>
#include <iomanip>
#include <sstream>

ReportManager::ReportManager(const std::string& csv_file_path)
    : total_reports_processed(0)
{
    // 确保父目录存在
    std::filesystem::path path(csv_file_path);
    if (path.has_parent_path() && !std::filesystem::exists(path.parent_path())) {
        try {
            std::filesystem::create_directories(path.parent_path());
        } catch (const std::exception& e) {
            std::cerr << "[ReportManager] Failed to create directory: "
                      << path.parent_path() << " - " << e.what() << std::endl;
        }
    }

    // 以追加模式打开（不会覆盖已有内容）
    csv_file.open(csv_file_path, std::ios::app);

    if (!csv_file.is_open()) {
        std::cerr << "[ReportManager] Warning: Cannot open CSV file: "
                  << csv_file_path << std::endl;
        return;
    }

    // 判断是否需要写入表头
    // 检查文件大小，如果为0则写入表头
    bool need_header = false;
    try {
        if (std::filesystem::exists(csv_file_path)) {
            need_header = (std::filesystem::file_size(csv_file_path) == 0);
        } else {
            need_header = true;  // 文件不存在，需要写入表头
        }
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error checking file size: " << e.what() << std::endl;
        need_header = true;  // 出错时默认写入表头
    }
    
    if (need_header) {
        writeCSVHeader();
    }
}

ReportManager::~ReportManager() {
    if (csv_file.is_open()) {
        csv_file.flush();
        csv_file.close();

        std::cout << "[ReportManager] Closed CSV file. Total reports processed: "
                  << total_reports_processed << std::endl;
    }
}

void ReportManager::setUiCallback(UiCallback callback) {
    ui_callback = std::move(callback);
}

void ReportManager::receiveReport(const ReportData& data) {
    // 第一步：持久化到 CSV（容错）
    bool csv_write_success = false;
    try {
        writeCSV(data);
        csv_write_success = true;
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error writing to CSV: " << e.what() << std::endl;
        // 不向上抛出，不影响 UI 回调和主流程
    }

    // 第二步：转发给 UI（若有注册回调，容错）
    try {
        if (ui_callback) {
            ui_callback(data);
        }
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error in UI callback: " << e.what() << std::endl;
        // 不向上抛出，确保主流程能继续工作
    }

    // 第三步：更新统计计数器（仅CSV写入成功时计数）
    if (csv_write_success) {
        total_reports_processed++;
    }
}

bool ReportManager::isFileOpen() const {
    return csv_file.is_open();
}

size_t ReportManager::getTotalReportsProcessed() const {
    return total_reports_processed;
}

void ReportManager::writeCSV(const ReportData& data) {
    // 安全检查
    if (!csv_file.is_open()) return;

    // 格式：TrackID,FrameIndex,Timestamp_ms,X,Y,Z
    csv_file << data.track_id         << ","
             << data.frame_index      << ","
             << data.timestamp_ms     << ","
             << data.x                << ","
             << data.y                << ","
             << data.z                << "\n";

    // 立即刷新缓冲区（确保每条记录即时落盘）
    csv_file.flush();
}

void ReportManager::writeCSVHeader() {
    if (!csv_file.is_open()) return;

    csv_file << "TrackID"
             << ",FrameIndex"
             << ",Timestamp_ms"
             << ",X"
             << ",Y"
             << ",Z"
             << "\n";

    csv_file.flush();
}

std::string ReportManager::generateDatedFilename(const std::string& base_name) {
    // 获取当前日期（使用线程安全的 localtime_s）
    std::time_t now = std::time(nullptr);
    std::tm local_time;
#ifdef _WIN32
    localtime_s(&local_time, &now);  // Windows 线程安全版本
#else
    localtime_r(&now, &local_time);  // POSIX 线程安全版本
#endif
    
    // 格式化日期为 YYYY-MM-DD
    std::ostringstream date_stream;
    date_stream << std::put_time(&local_time, "%Y-%m-%d");
    std::string date_str = date_stream.str();
    
    // 查找文件扩展名
    std::filesystem::path path(base_name);
    std::string stem = path.stem().string();
    std::string extension = path.extension().string();
    
    // 生成带日期的文件名
    return date_str + "_" + stem + extension;
}

void ReportManager::reset() {
    // 空函数，保持接口一致性
    // 设计说明：ReportManager的CSV文件和UI回调在生命周期内保持不变
    // 重置操作不关闭文件、不清除回调，仅用于满足接口规范
}
