#include <gtest/gtest.h>
#include "Cluster/KDTree.h"
#include <cmath>

// ========== 空树 ==========
TEST(KDTreeTest, BuildEmptyTree) {
    std::vector<Point3D> points;
    KDTree<Point3D> tree(points);
    EXPECT_EQ(tree.size(), 0u);

    auto result = tree.range_query(Point3D{0, 0, 0}, 100.0);
    EXPECT_TRUE(result.empty());
}

// ========== 单点树 ==========
TEST(KDTreeTest, BuildSinglePoint) {
    std::vector<Point3D> points = {{1.0, 2.0, 3.0}};
    KDTree<Point3D> tree(points);
    EXPECT_EQ(tree.size(), 1u);

    // 查询点与树中点重合
    auto result = tree.range_query(Point3D{1.0, 2.0, 3.0}, 0.5);
    EXPECT_EQ(result.size(), 1u);
    EXPECT_EQ(result[0], 0);

    // 查询点距离远
    result = tree.range_query(Point3D{100.0, 100.0, 100.0}, 0.5);
    EXPECT_TRUE(result.empty());
}

// ========== 小规模点云 ==========
TEST(KDTreeTest, BuildSmallCloud) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {1.0, 0.0, 0.0},
        {0.0, 1.0, 0.0},
        {0.0, 0.0, 1.0},
        {5.0, 5.0, 5.0}
    };
    KDTree<Point3D> tree(points);
    EXPECT_EQ(tree.size(), 5u);
}

// ========== 全部在范围内 ==========
TEST(KDTreeTest, RangeQuery_AllInRange) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {0.5, 0.0, 0.0},
        {0.0, 0.5, 0.0},
        {0.0, 0.0, 0.5}
    };
    KDTree<Point3D> tree(points);

    auto result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 10.0);
    EXPECT_EQ(result.size(), 4u);
}

// ========== 全部在范围外 ==========
TEST(KDTreeTest, RangeQuery_NoneInRange) {
    std::vector<Point3D> points = {
        {10.0, 10.0, 10.0},
        {20.0, 20.0, 20.0},
        {30.0, 30.0, 30.0}
    };
    KDTree<Point3D> tree(points);

    auto result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 1.0);
    EXPECT_TRUE(result.empty());
}

// ========== 部分匹配 ==========
TEST(KDTreeTest, RangeQuery_PartialMatch) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},   // 距离 0
        {1.0, 0.0, 0.0},   // 距离 1
        {3.0, 0.0, 0.0},   // 距离 3
        {10.0, 0.0, 0.0}   // 距离 10
    };
    KDTree<Point3D> tree(points);

    auto result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 2.0);
    EXPECT_EQ(result.size(), 2u);

    // 验证返回的索引是 0 和 1（顺序无关）
    std::sort(result.begin(), result.end());
    EXPECT_EQ(result[0], 0);
    EXPECT_EQ(result[1], 1);
}

// ========== 边界距离（恰好等于 eps，应包含） ==========
TEST(KDTreeTest, RangeQuery_ExactBoundary) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {2.0, 0.0, 0.0}   // 距离恰好 = 2.0
    };
    KDTree<Point3D> tree(points);

    auto result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 2.0);
    EXPECT_EQ(result.size(), 2u);
}

// ========== 距离平方一致性验证 ==========
TEST(KDTreeTest, RangeQuery_DistanceSquaredConsistency) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {1.0, 1.0, 1.0},   // 距离 = sqrt(3) ≈ 1.732
        {2.0, 2.0, 2.0}    // 距离 = sqrt(12) ≈ 3.464
    };
    KDTree<Point3D> tree(points);

    // eps=2.0: 应包含点0和点1（sqrt(3) < 2.0），不包含点2（sqrt(12) > 2.0）
    auto result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 2.0);
    EXPECT_EQ(result.size(), 2u);

    // eps=1.5: 仅包含点0
    result = tree.range_query(Point3D{0.0, 0.0, 0.0}, 1.5);
    EXPECT_EQ(result.size(), 1u);
    EXPECT_EQ(result[0], 0);
}

// ========== 520 点性能验证 ==========
TEST(KDTreeTest, Performance_520Points) {
    // 生成 520 个随机分布的点
    std::vector<Point3D> points(520);
    for (int i = 0; i < 520; ++i) {
        points[i].x = static_cast<double>(i % 100) * 0.5;
        points[i].y = static_cast<double>((i * 7) % 100) * 0.5;
        points[i].z = static_cast<double>((i * 13) % 100) * 0.5;
    }

    KDTree<Point3D> tree(points);
    EXPECT_EQ(tree.size(), 520u);

    // 执行 100 次范围查询，验证能正常完成
    int total_found = 0;
    for (int i = 0; i < 100; ++i) {
        auto result = tree.range_query(points[i], 5.0);
        total_found += static_cast<int>(result.size());
    }
    EXPECT_GT(total_found, 0);
}
