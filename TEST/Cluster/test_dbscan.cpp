#include <gtest/gtest.h>
#include "Cluster/DBSCAN.h"
#include "Cluster/PCDReader.h"
#include <cmath>
#include <algorithm>
#include <string>

// 自定义断言宏：验证三维坐标近似相等
#define EXPECT_POINT3D_NEAR(point, ex, ey, ez, tol) \
    EXPECT_NEAR((point).x, (ex), (tol));             \
    EXPECT_NEAR((point).y, (ey), (tol));             \
    EXPECT_NEAR((point).z, (ez), (tol))

// 按质心 x 坐标排序辅助函数
static std::vector<ClusterPoint> sorted_by_x(std::vector<ClusterPoint> v) {
    std::sort(v.begin(), v.end(),
              [](const ClusterPoint& a, const ClusterPoint& b) {
                  return a.x < b.x;
              });
    return v;
}

// ========== Cluster.md 用例一：双无人机标准场景 ==========
TEST(DBSCANTest, TestCase1_TwoDrones) {
    std::vector<Point3D> points = {
        // 无人机A（中心约在 (10, 20, 30)，12个点）
        {9.8, 19.9, 29.9}, {10.1, 20.1, 30.1}, {9.9, 20.0, 30.0},
        {10.2, 19.8, 29.8}, {10.0, 20.2, 30.2}, {9.7, 19.7, 29.7},
        {10.3, 20.3, 30.3}, {9.6, 19.6, 29.6}, {10.4, 20.4, 30.4},
        {9.5, 19.5, 29.5}, {10.5, 20.5, 30.5}, {9.95, 19.95, 29.95},

        // 无人机B（中心约在 (50, 60, 70)，8个点，与A相距 >40m）
        {49.8, 59.9, 69.9}, {50.1, 60.1, 70.1}, {49.9, 60.0, 70.0},
        {50.2, 59.8, 69.8}, {50.0, 60.2, 70.2}, {49.7, 59.7, 69.7},
        {50.3, 60.3, 70.3}, {49.6, 59.6, 69.6},
    };

    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(points);

    ASSERT_EQ(result.size(), 2u);

    auto sorted = sorted_by_x(result);

    // 簇A: 质心约 (10, 20, 30), member_count=12
    EXPECT_POINT3D_NEAR(sorted[0], 10.0, 20.0, 30.0, 0.5);
    EXPECT_EQ(sorted[0].member_count, 12);

    // 簇B: 质心约 (50, 60, 70), member_count=8
    EXPECT_POINT3D_NEAR(sorted[1], 50.0, 60.0, 70.0, 0.5);
    EXPECT_EQ(sorted[1].member_count, 8);
}

// ========== Cluster.md 用例二：含噪声点的场景 ==========
TEST(DBSCANTest, TestCase2_WithNoise) {
    std::vector<Point3D> points = {
        // 无人机A
        {9.8, 19.9, 29.9}, {10.1, 20.1, 30.1}, {9.9, 20.0, 30.0},
        {10.2, 19.8, 29.8}, {10.0, 20.2, 30.2}, {9.7, 19.7, 29.7},
        {10.3, 20.3, 30.3}, {9.6, 19.6, 29.6}, {10.4, 20.4, 30.4},
        {9.5, 19.5, 29.5}, {10.5, 20.5, 30.5}, {9.95, 19.95, 29.95},

        // 无人机B
        {49.8, 59.9, 69.9}, {50.1, 60.1, 70.1}, {49.9, 60.0, 70.0},
        {50.2, 59.8, 69.8}, {50.0, 60.2, 70.2}, {49.7, 59.7, 69.7},
        {50.3, 60.3, 70.3}, {49.6, 59.6, 69.6},

        // 3个孤立噪声点
        {100.0, 200.0, 300.0},
        {-10.0, -20.0, -30.0},
        {25.0, 40.0, 50.0}
    };

    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(points);

    // 噪声点被自动过滤，结果同用例一
    ASSERT_EQ(result.size(), 2u);

    auto sorted = sorted_by_x(result);
    EXPECT_POINT3D_NEAR(sorted[0], 10.0, 20.0, 30.0, 0.5);
    EXPECT_EQ(sorted[0].member_count, 12);
    EXPECT_POINT3D_NEAR(sorted[1], 50.0, 60.0, 70.0, 0.5);
    EXPECT_EQ(sorted[1].member_count, 8);
}

// ========== Cluster.md 用例三：空点云 ==========
TEST(DBSCANTest, TestCase3_EmptyCloud) {
    std::vector<Point3D> points;
    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(points);
    EXPECT_TRUE(result.empty());
}

// ========== 边界条件：点数不足 ==========
TEST(DBSCANTest, Boundary_PointsLessThanMinPts) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {0.5, 0.0, 0.0},
        {0.0, 0.5, 0.0}
    };
    DBSCAN dbscan(2.0, 5);  // min_pts=5 > 3个点
    auto result = dbscan.run(points);
    EXPECT_TRUE(result.empty());
}

// ========== 边界条件：全部为噪声 ==========
TEST(DBSCANTest, Boundary_AllNoise) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0},
        {10.0, 0.0, 0.0},
        {20.0, 0.0, 0.0},
        {30.0, 0.0, 0.0},
        {40.0, 0.0, 0.0},
        {50.0, 0.0, 0.0},
        {60.0, 0.0, 0.0},
        {70.0, 0.0, 0.0},
        {80.0, 0.0, 0.0},
        {90.0, 0.0, 0.0}
    };
    DBSCAN dbscan(0.1, 5);  // eps 极小，无点能形成核心点
    auto result = dbscan.run(points);
    EXPECT_TRUE(result.empty());
}

// ========== 边界条件：单个大簇 ==========
TEST(DBSCANTest, Boundary_SingleLargeCluster) {
    // 20个密集点，全部互相在 eps 范围内
    std::vector<Point3D> points;
    for (int i = 0; i < 20; ++i) {
        points.push_back({
            static_cast<double>(i) * 0.1,
            static_cast<double>(i) * 0.1,
            static_cast<double>(i) * 0.1
        });
    }
    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(points);

    ASSERT_EQ(result.size(), 1u);
    EXPECT_EQ(result[0].member_count, 20);
}

// ========== 边界条件：Eps 过大 ==========
TEST(DBSCANTest, Boundary_EpsTooLarge) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0}, {1.0, 0.0, 0.0}, {2.0, 0.0, 0.0},
        {10.0, 10.0, 10.0}, {20.0, 20.0, 20.0}
    };
    DBSCAN dbscan(1000.0, 3);  // eps=1000 所有点归一簇
    auto result = dbscan.run(points);

    ASSERT_EQ(result.size(), 1u);
    EXPECT_EQ(result[0].member_count, 5);
}

// ========== 边界条件：MinPts 过大 ==========
TEST(DBSCANTest, Boundary_MinPtsTooLarge) {
    std::vector<Point3D> points = {
        {0.0, 0.0, 0.0}, {0.1, 0.0, 0.0}, {0.0, 0.1, 0.0},
        {0.0, 0.0, 0.1}, {0.1, 0.1, 0.1}
    };
    DBSCAN dbscan(2.0, 1000);  // min_pts 极大，无核心点
    auto result = dbscan.run(points);
    EXPECT_TRUE(result.empty());
}

// ========== 边界条件：重复点 ==========
TEST(DBSCANTest, Boundary_DuplicatePoints) {
    std::vector<Point3D> points = {
        {5.0, 5.0, 5.0},
        {5.0, 5.0, 5.0},
        {5.0, 5.0, 5.0},
        {5.0, 5.0, 5.0},
        {5.0, 5.0, 5.0}
    };
    DBSCAN dbscan(2.0, 3);
    auto result = dbscan.run(points);

    ASSERT_EQ(result.size(), 1u);
    EXPECT_EQ(result[0].member_count, 5);
    EXPECT_DOUBLE_EQ(result[0].x, 5.0);
    EXPECT_DOUBLE_EQ(result[0].y, 5.0);
    EXPECT_DOUBLE_EQ(result[0].z, 5.0);
}

// ========== run_full 返回逐点标签 ==========
TEST(DBSCANTest, RunFull_PointLabels) {
    std::vector<Point3D> points = {
        // 簇0
        {0.0, 0.0, 0.0}, {0.1, 0.0, 0.0}, {0.0, 0.1, 0.0},
        {0.0, 0.0, 0.1}, {0.1, 0.1, 0.1},
        // 噪声
        {100.0, 100.0, 100.0}
    };
    DBSCAN dbscan(2.0, 3);
    auto result = dbscan.run_full(points);

    ASSERT_EQ(result.point_labels.size(), 6u);

    // 前5个点应属于同一簇
    int cluster_id = result.point_labels[0];
    EXPECT_GE(cluster_id, 0);
    for (int i = 1; i < 5; ++i) {
        EXPECT_EQ(result.point_labels[i], cluster_id);
    }

    // 噪声点标签为 -1
    EXPECT_EQ(result.point_labels[5], -1);
}

// ========== 集成测试：读取实际 PCD 数据 ==========
TEST(DBSCANTest, RealPCDData_Clustering) {
    std::string pcd_dir = TEST_DATA_DIR;
    std::string pcd_path = pcd_dir + "/frame_0000.pcd";

    std::vector<Point3D> points;
    try {
        points = PCDReader::read(pcd_path);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试数据不可用: " << pcd_path;
    }

    ASSERT_EQ(points.size(), 520u);

    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(points);

    // 模拟数据中有 20 个目标点 + 500 个杂波点
    // eps=2.0, min_pts=5 应至少检测出 1 个簇
    EXPECT_GE(result.size(), 1u);

    // 最大簇的 member_count 应接近目标点数（约 20）
    int max_count = 0;
    for (const auto& c : result) {
        max_count = std::max(max_count, c.member_count);
    }
    EXPECT_GE(max_count, 10);  // 至少应有 10 个点以上
}
