#include "DBSCAN.h"
#include <queue>

DBSCAN::DBSCAN(double eps, int min_pts)
    : eps_(eps), min_pts_(min_pts)
{
}

std::vector<ClusterPoint> DBSCAN::run(const std::vector<Point3D>& points) {
    return run_full(points).centroids;
}

DBSCANResult DBSCAN::run_full(const std::vector<Point3D>& points) {
    DBSCANResult result;
    const int n = static_cast<int>(points.size());

    // ---------- 前置校验（Cluster.md 第0步） ----------
    if (n == 0 || n < min_pts_) {
        result.point_labels.assign(n, -1);
        return result;
    }

    // ---------- 阶段一：构建 KD-Tree ----------
    build_index(points);

    // ---------- 阶段二：核心点检测 ----------
    detect_core_points(points);

    // ---------- 阶段三：BFS 聚类扩展 ----------
    auto clusters = bfs_cluster_expansion();

    // ---------- 阶段四：质心计算 ----------
    result.centroids = compute_centroids(points, clusters);

    // 构建逐点标签（-1=噪声，>=0=簇编号）
    result.point_labels.assign(n, -1);
    for (int c = 0; c < static_cast<int>(clusters.size()); ++c) {
        for (int idx : clusters[c]) {
            result.point_labels[idx] = c;
        }
    }

    return result;
}

// ---------- 阶段一：构建 KD-Tree 空间索引 ----------
void DBSCAN::build_index(const std::vector<Point3D>& points) {
    kdtree_ = std::make_unique<KDTree<Point3D>>(points);
}

// ---------- 阶段二：核心点检测 ----------
void DBSCAN::detect_core_points(const std::vector<Point3D>& points) {
    const int n = static_cast<int>(points.size());
    is_core_.assign(n, false);
    neighbors_cache_.resize(n);

    for (int i = 0; i < n; ++i) {
        // 半径查询，返回距离 <= eps 的所有点索引
        neighbors_cache_[i] = kdtree_->range_query(points[i], eps_);
        // 若邻域点数 >= min_pts，标记为核心点
        if (static_cast<int>(neighbors_cache_[i].size()) >= min_pts_) {
            is_core_[i] = true;
        }
    }
}

// ---------- 阶段三：BFS 聚类扩展 ----------
std::vector<std::vector<int>> DBSCAN::bfs_cluster_expansion() {
    const int n = static_cast<int>(is_core_.size());
    std::vector<bool> visited(n, false);
    std::vector<std::vector<int>> clusters;

    for (int i = 0; i < n; ++i) {
        if (visited[i]) continue;       // 已处理，跳过
        if (!is_core_[i]) continue;     // 非核心点不启动新簇

        // 启动新簇
        std::vector<int> current_cluster;
        std::queue<int> queue;
        queue.push(i);
        visited[i] = true;

        while (!queue.empty()) {
            const int idx = queue.front();
            queue.pop();
            current_cluster.push_back(idx);

            // 仅核心点进行邻域扩展
            if (is_core_[idx]) {
                // 防御性编程：检查索引范围
                if (idx >= 0 && idx < static_cast<int>(neighbors_cache_.size())) {
                    for (int nb_idx : neighbors_cache_[idx]) {
                        if (nb_idx >= 0 && nb_idx < n && !visited[nb_idx]) {
                            visited[nb_idx] = true;
                            queue.push(nb_idx);
                        }
                    }
                }
            }
            // 非核心点（边界点）：仅自身加入簇，不再扩展
        }

        if (!current_cluster.empty()) {
            clusters.push_back(std::move(current_cluster));
        }
    }

    return clusters;
}

// ---------- 阶段四：质心计算与结果封装 ----------
std::vector<ClusterPoint> DBSCAN::compute_centroids(
    const std::vector<Point3D>& points,
    const std::vector<std::vector<int>>& clusters)
{
    std::vector<ClusterPoint> result;
    result.reserve(clusters.size());

    for (const auto& cluster_indices : clusters) {
        const int n = static_cast<int>(cluster_indices.size());
        
        // 防御性编程：空簇跳过，避免除零
        if (n == 0) continue;
        
        double sum_x = 0.0, sum_y = 0.0, sum_z = 0.0;

        for (int idx : cluster_indices) {
            sum_x += points[idx].x;
            sum_y += points[idx].y;
            sum_z += points[idx].z;
        }

        ClusterPoint centroid;
        centroid.x = sum_x / n;
        centroid.y = sum_y / n;
        centroid.z = sum_z / n;
        centroid.member_count = n;
        result.push_back(centroid);
    }

    return result;
}
