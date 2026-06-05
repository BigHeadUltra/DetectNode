#ifndef DBSCAN_H
#define DBSCAN_H

#include "DetectConfig.h"
#include "KDTree.h"
#include <vector>
#include <memory>

/// DBSCAN 完整聚类结果（含质心与逐点标签）
struct DBSCANResult {
    std::vector<ClusterPoint> centroids;   // 簇质心列表
    std::vector<int> point_labels;         // 每个点的簇编号（-1=噪声）
};

/// 基于 DBSCAN 的三维点云聚类
/// 严格按 Cluster.md 算法文档的 4 阶段流程实现
class DBSCAN {
public:
    /// @param eps     邻域半径（米）
    /// @param min_pts 核心点最小邻域点数
    DBSCAN(double eps, int min_pts);

    /// 执行聚类，返回簇质心列表
    std::vector<ClusterPoint> run(const std::vector<Point3D>& points);

    /// 执行聚类，返回完整结果（质心 + 逐点标签）
    DBSCANResult run_full(const std::vector<Point3D>& points);

    double get_eps() const { return eps_; }
    int get_min_pts() const { return min_pts_; }

private:
    /// 阶段一：构建 KD-Tree 空间索引
    void build_index(const std::vector<Point3D>& points);

    /// 阶段二：核心点检测（range_query + 缓存邻域 + 标记 is_core）
    void detect_core_points(const std::vector<Point3D>& points);

    /// 阶段三：BFS 聚类扩展
    /// @return 每簇的点索引列表
    std::vector<std::vector<int>> bfs_cluster_expansion();

    /// 阶段四：质心计算与结果封装
    std::vector<ClusterPoint> compute_centroids(
        const std::vector<Point3D>& points,
        const std::vector<std::vector<int>>& clusters);

    double eps_;
    int min_pts_;
    std::unique_ptr<KDTree<Point3D>> kdtree_;
    std::vector<bool> is_core_;                       // 核心点标记
    std::vector<std::vector<int>> neighbors_cache_;   // 邻域缓存
};

#endif // DBSCAN_H
