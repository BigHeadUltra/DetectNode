#ifndef TRACK_MANAGER_H
#define TRACK_MANAGER_H

#include <vector>
#include <memory>
#include "Track.h"
#include "IdManager.h"

/// ReportManager的前置声明（实现在独立文档trackRpt.md中）
class ReportManager;

/// 航迹管理器：多目标跟踪系统的核心组件
/// 负责航迹生命周期管理、数据关联、外推维持、ID分配与回收
class TrackManager {
public:
    /// 构造函数
    /// @param report_mgr 上报管理器的共享指针（可为nullptr用于测试）
    /// @param dt_ 帧间隔（秒），默认使用detect::config::DT
    TrackManager(std::shared_ptr<ReportManager> report_mgr = nullptr,
                 double dt_ = detect::config::DT);

    /// 处理一帧检测数据（主入口）
    /// @param detections 当前帧的所有检测点（来自Cluster模块）
    /// @param timestamp_ms 时间戳（毫秒级Unix时间）
    void processFrame(const std::vector<Point3D>& detections,
                      long long timestamp_ms);

    /// 获取当前活跃航迹数量（监控/调试用）
    size_t getActiveTrackCount() const;

    /// 获取指定状态的航迹数量
    /// @param state 目标状态
    size_t getTrackCountByState(TrackState state) const;

    /// 重置TrackManager状态，清除所有航迹
    void reset();

private:
    // ===== 成员变量 =====
    std::vector<std::unique_ptr<Track>> tracks;  // 航迹容器
    IdManager id_manager;                         // ID分配器
    std::shared_ptr<ReportManager> report_manager; // 上报管理器

    // 配置参数
    double dt;                                    // 帧间隔
    double gate_radius;                           // 波门半径
    int min_hits_confirm;                         // TENT→CONF阈值
    int min_hits_report;                          // CONF→REP阈值
    int max_misses;                               // 最大连续失配次数
    int global_frame_counter;                     // 全局帧序号

    // ===== 私有辅助方法 =====

    /// 择优选择：根据航迹历史选择最佳候选点
    int selectBestCandidate(const Track& track,
                            const std::vector<Point3D>& detections,
                            const std::vector<int>& candidates,
                            double frame_dt);

    /// 最近邻择优（历史不足时使用）
    int selectBestCandidate_NearestNeighbor(
        const Track& track,
        const std::vector<Point3D>& detections,
        const std::vector<int>& candidate_indices);

    /// 角度择优（有足够历史时使用）
    int selectBestCandidate_AngleBased(
        const Track& track,
        const std::vector<Point3D>& detections,
        const std::vector<int>& candidate_indices,
        double dt);

    /// 失配处理
    void handleMiss(Track& track);

    /// 清理已终止的航迹
    void cleanupTerminatedTracks();

    /// 为未匹配的检测点创建新航迹
    void createNewTracksForUnusedDetections(
        const std::vector<Point3D>& detections,
        const std::vector<bool>& used);

    /// 收集上报数据
    void collectReports(long long timestamp_ms);
};

#endif // TRACK_MANAGER_H
