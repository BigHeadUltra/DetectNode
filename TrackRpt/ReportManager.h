#ifndef REPORT_MANAGER_H
#define REPORT_MANAGER_H

#include <fstream>
#include <string>
#include <functional>
#include <memory>
#include "DetectConfig.h"

/// UI 回调函数类型别名
using UiCallback = std::function<void(const ReportData&)>;

/**
 * @class ReportManager
 * @brief 航迹上报管理器
 *
 * 负责：
 * - 接收上报数据
 * - 写入 CSV 文件
 * - 调用 UI 回调
 */
class ReportManager {
public:
    /**
     * @brief 构造函数：打开 CSV 文件并准备写入
     * @param csv_file_path CSV 文件路径
     */
    explicit ReportManager(const std::string& csv_file_path);
    
    /**
     * @brief 生成带日期的CSV文件名
     * @param base_name 基础文件名（如 "tracks.csv"）
     * @return 带日期前缀的文件名（如 "2026-05-31_tracks.csv"）
     */
    static std::string generateDatedFilename(const std::string& base_name);

    /**
     * @brief 析构函数：关闭文件流
     */
    ~ReportManager();

    // 禁用拷贝（防止多个实例同时操作同一文件）
    ReportManager(const ReportManager&) = delete;
    ReportManager& operator=(const ReportManager&) = delete;

    // 允许移动（支持智能指针管理）
    ReportManager(ReportManager&&) = default;
    ReportManager& operator=(ReportManager&&) = default;

    /**
     * @brief 注册 UI 回调函数
     * @param callback 符合 UiCallback 签名的可调用对象
     */
    void setUiCallback(UiCallback callback);

    /**
     * @brief 接收并处理一条上报数据（核心入口）
     * @param data 待处理的上报数据
     */
    void receiveReport(const ReportData& data);

    /**
     * @brief 检查 CSV 文件是否正常打开
     * @return true 文件可用；false 文件打开失败或已关闭
     */
    bool isFileOpen() const;

    /**
     * @brief 获取当前已处理的报告总数
     */
    size_t getTotalReportsProcessed() const;

    /**
     * @brief 重置ReportManager状态（空函数，保持接口一致性）
     */
    void reset();

private:
    std::ofstream csv_file;           // CSV 文件输出流
    UiCallback ui_callback;            // UI 回调（可为空）
    size_t total_reports_processed;    // 处理计数器

    /**
     * @brief 内部方法：将单条数据写入 CSV
     */
    void writeCSV(const ReportData& data);

    /**
     * @brief 内部方法：写入 CSV 表头（仅在新文件时调用）
     */
    void writeCSVHeader();
};

#endif // REPORT_MANAGER_H
