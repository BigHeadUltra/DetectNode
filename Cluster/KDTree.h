#ifndef KDTREE_H
#define KDTREE_H

#include "DetectConfig.h"
#include <vector>
#include <algorithm>
#include <cstddef>
#include <stdexcept>
#include <string>

/// KD-Tree 空间索引（三维，header-only 模板类）
/// 支持构建与范围查询，严格按 Cluster.md 阶段一实现
template<typename PointT>
class KDTree {
public:
    /// 构造 KD-Tree，立即构建树结构。复杂度 O(N log N)
    /// @param points 点云数据（拷贝存储，确保生命周期安全）
    explicit KDTree(const std::vector<PointT>& points)
        : points_storage_(points)  // 拥有自己的副本，避免悬空指针
    {
        const int n = static_cast<int>(points_storage_.size());
        if (n == 0) {
            root_ = -1;
            return;
        }
        
        // 防御性编程：检查点云数量是否过大，避免内存分配失败
        constexpr int MAX_POINTS = 10'000'000;  // 1000万点上限
        if (n > MAX_POINTS) {
            throw std::runtime_error("KDTree: 点云数量超出上限(" + std::to_string(MAX_POINTS) + ")");
        }
        
        indices_.resize(n);
        for (int i = 0; i < n; ++i) {
            indices_[i] = i;
        }
        nodes_.reserve(n);
        root_ = build_recursive(0, n, 0);
    }

    /// 范围查询：返回距离 query <= radius 的所有点在原始数组中的索引
    /// 使用距离平方优化，避免开方运算
    std::vector<int> range_query(const PointT& query, double radius) const {
        std::vector<int> result;
        if (root_ == -1) return result;
        const double radius_sq = radius * radius;
        range_search(root_, query, radius_sq, result);
        return result;
    }

    /// 返回树中点的数量
    std::size_t size() const {
        return indices_.size();
    }

private:
    /// KD-Tree 内部节点结构
    struct Node {
        int point_index;  // 在 indices_ 中的位置（非原始索引）
        int left;         // 左子树节点索引（-1 为空）
        int right;        // 右子树节点索引（-1 为空）
        int split_dim;    // 分割维度（0=x, 1=y, 2=z）
    };

    /// 递归构建 KD-Tree，交替维度分割
    /// @param begin 区间起始（indices_ 中的下标）
    /// @param end   区间结束（不含）
    /// @param depth 当前深度（决定分割维度）
    /// @return 创建的节点在 nodes_ 中的索引
    int build_recursive(int begin, int end, int depth) {
        if (begin >= end) return -1;

        const int dim = depth % 3;  // 交替维度：0=x, 1=y, 2=z
        const int mid = begin + (end - begin) / 2;  // 避免 (begin + end) 整数溢出

        // 使用 nth_element 按 dim 维度排序取中位数，O(N) 保证平衡
        std::nth_element(
            indices_.begin() + begin,
            indices_.begin() + mid,
            indices_.begin() + end,
            [this, dim](int a, int b) {
                return get_coord(points_storage_[a], dim) < get_coord(points_storage_[b], dim);
            }
        );

        const int node_idx = static_cast<int>(nodes_.size());
        nodes_.push_back(Node{mid, -1, -1, dim});

        nodes_[node_idx].left  = build_recursive(begin, mid, depth + 1);
        nodes_[node_idx].right = build_recursive(mid + 1, end, depth + 1);

        return node_idx;
    }

    /// 递归范围搜索
    /// @param node_idx 当前节点索引
    /// @param query    查询点
    /// @param radius_sq 半径平方
    /// @param result   结果索引集合
    void range_search(int node_idx, const PointT& query,
                      double radius_sq, std::vector<int>& result) const {
        if (node_idx == -1) return;

        const Node& node = nodes_[node_idx];
        const PointT& p = points_storage_[indices_[node.point_index]];

        // 判断当前节点对应的点是否在查询半径内
        const double dist_sq = euclidean_distance_sq(p, query);
        if (dist_sq <= radius_sq) {
            result.push_back(indices_[node.point_index]);
        }

        // 计算查询点到分割超平面的距离
        const double diff = get_coord(query, node.split_dim) - get_coord(p, node.split_dim);
        const double diff_sq = diff * diff;

        // 先搜索近侧子树
        const int near_child = (diff < 0.0) ? node.left : node.right;
        const int far_child  = (diff < 0.0) ? node.right : node.left;

        range_search(near_child, query, radius_sq, result);

        // 仅当分割面距离平方 <= radius_sq 时才搜索远侧子树（关键剪枝）
        if (diff_sq <= radius_sq) {
            range_search(far_child, query, radius_sq, result);
        }
    }

    std::vector<PointT> points_storage_;     // 拥有的点云数据副本（生命周期安全）
    std::vector<int> indices_;           // 点索引的排列数组
    std::vector<Node> nodes_;            // 节点池（连续存储，cache 友好）
    int root_ = -1;                      // 根节点索引
};

#endif // KDTREE_H
