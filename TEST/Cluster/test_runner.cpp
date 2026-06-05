/**
 * 轻量级测试运行器（无需 Google Test 依赖）
 * 用于验证 Cluster.md 中定义的全部测试用例和边界条件
 *
 * 编译: g++ -std=c++17 -static -I. -ICluster test_runner.cpp DBSCAN.cpp PCDReader.cpp -o test_runner.exe
 */
#include "DetectConfig.h"
#include "Cluster/KDTree.h"
#include "Cluster/DBSCAN.h"
#include "Cluster/PCDReader.h"

#include <iostream>
#include <vector>
#include <string>
#include <cmath>
#include <algorithm>
#include <functional>
#include <sstream>

// ===== 轻量级测试框架 =====
static int g_pass = 0;
static int g_fail = 0;
static int g_total = 0;

#define TEST_CASE(name) \
    static void test_##name(); \
    static bool reg_##name = (register_test(#name, test_##name), true); \
    static void test_##name()

#define EXPECT_TRUE(expr) do { \
    g_total++; \
    if (!(expr)) { \
        std::cerr << "  FAIL: " << #expr << " at " << __FILE__ << ":" << __LINE__ << "\n"; \
        g_fail++; \
    } else { g_pass++; } \
} while(0)

#define EXPECT_FALSE(expr) EXPECT_TRUE(!(expr))

#define EXPECT_EQ(a, b) do { \
    g_total++; \
    auto va_ = (a); auto vb_ = (b); \
    if (va_ != vb_) { \
        std::cerr << "  FAIL: " << #a << " == " << #b \
                  << " (" << va_ << " != " << vb_ << ")" \
                  << " at " << __FILE__ << ":" << __LINE__ << "\n"; \
        g_fail++; \
    } else { g_pass++; } \
} while(0)

#define EXPECT_NEAR(a, b, tol) do { \
    g_total++; \
    double va_ = (a); double vb_ = (b); double vt_ = (tol); \
    if (std::abs(va_ - vb_) > vt_) { \
        std::cerr << "  FAIL: |" << #a << " - " << #b \
                  << "| <= " << #tol << " (" << va_ << " vs " << vb_ \
                  << ", diff=" << std::abs(va_-vb_) << ")" \
                  << " at " << __FILE__ << ":" << __LINE__ << "\n"; \
        g_fail++; \
    } else { g_pass++; } \
} while(0)

#define EXPECT_THROW(expr, exc_type) do { \
    g_total++; \
    bool caught_ = false; \
    try { expr; } catch (const exc_type&) { caught_ = true; } catch (...) {} \
    if (!caught_) { \
        std::cerr << "  FAIL: expected " << #exc_type << " from " << #expr \
                  << " at " << __FILE__ << ":" << __LINE__ << "\n"; \
        g_fail++; \
    } else { g_pass++; } \
} while(0)

struct TestEntry {
    std::string name;
    std::function<void()> func;
};
static std::vector<TestEntry>& get_tests() {
    static std::vector<TestEntry> tests;
    return tests;
}
static void register_test(const std::string& name, std::function<void()> func) {
    get_tests().push_back({name, func});
}

// ===== 辅助函数 =====
static std::vector<ClusterPoint> sorted_by_x(std::vector<ClusterPoint> v) {
    std::sort(v.begin(), v.end(),
              [](const ClusterPoint& a, const ClusterPoint& b) { return a.x < b.x; });
    return v;
}

static const std::string TEST_PCD_DIR = "点云生成/matplot/linear_outpos";

// ====================================================================
// KD-Tree 测试
// ====================================================================

TEST_CASE(KDTree_BuildEmpty) {
    std::vector<Point3D> pts;
    KDTree<Point3D> tree(pts);
    EXPECT_EQ(tree.size(), 0u);
    auto r = tree.range_query(Point3D{0,0,0}, 100.0);
    EXPECT_TRUE(r.empty());
}

TEST_CASE(KDTree_BuildSingle) {
    std::vector<Point3D> pts = {{1.0, 2.0, 3.0}};
    KDTree<Point3D> tree(pts);
    EXPECT_EQ(tree.size(), 1u);
    auto r = tree.range_query(Point3D{1.0, 2.0, 3.0}, 0.5);
    EXPECT_EQ(r.size(), 1u);
    r = tree.range_query(Point3D{100.0, 100.0, 100.0}, 0.5);
    EXPECT_TRUE(r.empty());
}

TEST_CASE(KDTree_AllInRange) {
    std::vector<Point3D> pts = {{0,0,0},{0.5,0,0},{0,0.5,0},{0,0,0.5}};
    KDTree<Point3D> tree(pts);
    auto r = tree.range_query(Point3D{0,0,0}, 10.0);
    EXPECT_EQ(r.size(), 4u);
}

TEST_CASE(KDTree_NoneInRange) {
    std::vector<Point3D> pts = {{10,10,10},{20,20,20},{30,30,30}};
    KDTree<Point3D> tree(pts);
    auto r = tree.range_query(Point3D{0,0,0}, 1.0);
    EXPECT_TRUE(r.empty());
}

TEST_CASE(KDTree_PartialMatch) {
    std::vector<Point3D> pts = {{0,0,0},{1,0,0},{3,0,0},{10,0,0}};
    KDTree<Point3D> tree(pts);
    auto r = tree.range_query(Point3D{0,0,0}, 2.0);
    EXPECT_EQ(r.size(), 2u);
    std::sort(r.begin(), r.end());
    EXPECT_EQ(r[0], 0);
    EXPECT_EQ(r[1], 1);
}

TEST_CASE(KDTree_ExactBoundary) {
    std::vector<Point3D> pts = {{0,0,0},{2,0,0}};
    KDTree<Point3D> tree(pts);
    auto r = tree.range_query(Point3D{0,0,0}, 2.0);
    EXPECT_EQ(r.size(), 2u);  // 距离恰好=2.0 应包含
}

TEST_CASE(KDTree_520Points) {
    std::vector<Point3D> pts(520);
    for (int i = 0; i < 520; ++i) {
        pts[i] = {double(i%100)*0.5, double((i*7)%100)*0.5, double((i*13)%100)*0.5};
    }
    KDTree<Point3D> tree(pts);
    EXPECT_EQ(tree.size(), 520u);
    int total = 0;
    for (int i = 0; i < 100; ++i) {
        auto r = tree.range_query(pts[i], 5.0);
        total += (int)r.size();
    }
    EXPECT_TRUE(total > 0);
}

// ====================================================================
// DBSCAN 测试 (覆盖 Cluster.md 全部用例)
// ====================================================================

TEST_CASE(DBSCAN_Case1_TwoDrones) {
    std::vector<Point3D> pts = {
        {9.8,19.9,29.9},{10.1,20.1,30.1},{9.9,20.0,30.0},
        {10.2,19.8,29.8},{10.0,20.2,30.2},{9.7,19.7,29.7},
        {10.3,20.3,30.3},{9.6,19.6,29.6},{10.4,20.4,30.4},
        {9.5,19.5,29.5},{10.5,20.5,30.5},{9.95,19.95,29.95},
        {49.8,59.9,69.9},{50.1,60.1,70.1},{49.9,60.0,70.0},
        {50.2,59.8,69.8},{50.0,60.2,70.2},{49.7,59.7,69.7},
        {50.3,60.3,70.3},{49.6,59.6,69.6},
    };
    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(pts);
    EXPECT_EQ(result.size(), 2u);
    auto s = sorted_by_x(result);
    EXPECT_NEAR(s[0].x, 10.0, 0.5);
    EXPECT_NEAR(s[0].y, 20.0, 0.5);
    EXPECT_NEAR(s[0].z, 30.0, 0.5);
    EXPECT_EQ(s[0].member_count, 12);
    EXPECT_NEAR(s[1].x, 50.0, 0.5);
    EXPECT_NEAR(s[1].y, 60.0, 0.5);
    EXPECT_NEAR(s[1].z, 70.0, 0.5);
    EXPECT_EQ(s[1].member_count, 8);
}

TEST_CASE(DBSCAN_Case2_WithNoise) {
    std::vector<Point3D> pts = {
        {9.8,19.9,29.9},{10.1,20.1,30.1},{9.9,20.0,30.0},
        {10.2,19.8,29.8},{10.0,20.2,30.2},{9.7,19.7,29.7},
        {10.3,20.3,30.3},{9.6,19.6,29.6},{10.4,20.4,30.4},
        {9.5,19.5,29.5},{10.5,20.5,30.5},{9.95,19.95,29.95},
        {49.8,59.9,69.9},{50.1,60.1,70.1},{49.9,60.0,70.0},
        {50.2,59.8,69.8},{50.0,60.2,70.2},{49.7,59.7,69.7},
        {50.3,60.3,70.3},{49.6,59.6,69.6},
        {100.0,200.0,300.0},{-10.0,-20.0,-30.0},{25.0,40.0,50.0},
    };
    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(pts);
    EXPECT_EQ(result.size(), 2u);
    auto s = sorted_by_x(result);
    EXPECT_EQ(s[0].member_count, 12);
    EXPECT_EQ(s[1].member_count, 8);
}

TEST_CASE(DBSCAN_Case3_EmptyCloud) {
    std::vector<Point3D> pts;
    DBSCAN dbscan(2.0, 5);
    auto result = dbscan.run(pts);
    EXPECT_TRUE(result.empty());
}

TEST_CASE(DBSCAN_Boundary_PointsLessThanMinPts) {
    std::vector<Point3D> pts = {{0,0,0},{0.5,0,0},{0,0.5,0}};
    DBSCAN dbscan(2.0, 5);
    EXPECT_TRUE(dbscan.run(pts).empty());
}

TEST_CASE(DBSCAN_Boundary_AllNoise) {
    std::vector<Point3D> pts;
    for (int i = 0; i < 10; ++i) pts.push_back({double(i*10), 0, 0});
    DBSCAN dbscan(0.1, 5);
    EXPECT_TRUE(dbscan.run(pts).empty());
}

TEST_CASE(DBSCAN_Boundary_SingleLargeCluster) {
    std::vector<Point3D> pts;
    for (int i = 0; i < 20; ++i) pts.push_back({i*0.1, i*0.1, i*0.1});
    DBSCAN dbscan(2.0, 5);
    auto r = dbscan.run(pts);
    EXPECT_EQ(r.size(), 1u);
    EXPECT_EQ(r[0].member_count, 20);
}

TEST_CASE(DBSCAN_Boundary_EpsTooLarge) {
    std::vector<Point3D> pts = {{0,0,0},{1,0,0},{2,0,0},{10,10,10},{20,20,20}};
    DBSCAN dbscan(1000.0, 3);
    auto r = dbscan.run(pts);
    EXPECT_EQ(r.size(), 1u);
    EXPECT_EQ(r[0].member_count, 5);
}

TEST_CASE(DBSCAN_Boundary_MinPtsTooLarge) {
    std::vector<Point3D> pts = {{0,0,0},{0.1,0,0},{0,0.1,0},{0,0,0.1},{0.1,0.1,0.1}};
    DBSCAN dbscan(2.0, 1000);
    EXPECT_TRUE(dbscan.run(pts).empty());
}

TEST_CASE(DBSCAN_Boundary_DuplicatePoints) {
    std::vector<Point3D> pts(5, {5.0, 5.0, 5.0});
    DBSCAN dbscan(2.0, 3);
    auto r = dbscan.run(pts);
    EXPECT_EQ(r.size(), 1u);
    EXPECT_EQ(r[0].member_count, 5);
    EXPECT_NEAR(r[0].x, 5.0, 0.001);
}

TEST_CASE(DBSCAN_RunFull_PointLabels) {
    std::vector<Point3D> pts = {
        {0,0,0},{0.1,0,0},{0,0.1,0},{0,0,0.1},{0.1,0.1,0.1},
        {100,100,100}
    };
    DBSCAN dbscan(2.0, 3);
    auto result = dbscan.run_full(pts);
    EXPECT_EQ(result.point_labels.size(), 6u);
    int cid = result.point_labels[0];
    EXPECT_TRUE(cid >= 0);
    for (int i = 1; i < 5; ++i) EXPECT_EQ(result.point_labels[i], cid);
    EXPECT_EQ(result.point_labels[5], -1);
}

TEST_CASE(DBSCAN_RealPCD) {
    std::string path = TEST_PCD_DIR + "/frame_0000.pcd";
    std::vector<Point3D> pts;
    try { pts = PCDReader::read(path); } catch (...) {
        std::cerr << "  SKIP: PCD test data unavailable\n";
        return;
    }
    EXPECT_EQ(pts.size(), 520u);
    DBSCAN dbscan(2.0, 5);
    auto r = dbscan.run(pts);
    EXPECT_TRUE(r.size() >= 1u);
    int max_c = 0;
    for (auto& c : r) max_c = std::max(max_c, c.member_count);
    EXPECT_TRUE(max_c >= 10);
}

// ====================================================================
// PCDReader 测试
// ====================================================================

TEST_CASE(PCD_ReadValid) {
    try {
        auto pts = PCDReader::read(TEST_PCD_DIR + "/frame_0000.pcd");
        EXPECT_EQ(pts.size(), 520u);
    } catch (...) {
        std::cerr << "  SKIP: PCD test data unavailable\n";
    }
}

TEST_CASE(PCD_FirstPoint) {
    try {
        auto pts = PCDReader::read(TEST_PCD_DIR + "/frame_0000.pcd");
        EXPECT_NEAR(pts[0].x, 7.828333, 0.001);
        EXPECT_NEAR(pts[0].y, 41.230606, 0.001);
        EXPECT_NEAR(pts[0].z, 15.306416, 0.001);
    } catch (...) {
        std::cerr << "  SKIP: PCD test data unavailable\n";
    }
}

TEST_CASE(PCD_NonexistentFile) {
    EXPECT_THROW(PCDReader::read("no_such_file_12345.pcd"), std::runtime_error);
}

TEST_CASE(PCD_ReadDirectory) {
    try {
        auto frames = PCDReader::read_directory(TEST_PCD_DIR);
        EXPECT_EQ(frames.size(), 100u);
        if (!frames.empty()) EXPECT_EQ(frames[0].size(), 520u);
    } catch (...) {
        std::cerr << "  SKIP: PCD test dir unavailable\n";
    }
}

TEST_CASE(PCD_ReadDirWithLimit) {
    try {
        auto frames = PCDReader::read_directory(TEST_PCD_DIR, 5);
        EXPECT_EQ(frames.size(), 5u);
    } catch (...) {
        std::cerr << "  SKIP: PCD test dir unavailable\n";
    }
}

TEST_CASE(PCD_NonexistentDir) {
    EXPECT_THROW(PCDReader::read_directory("no_such_dir_12345"), std::runtime_error);
}

// ====================================================================
// 距离函数测试
// ====================================================================

TEST_CASE(Distance_EuclideanSq) {
    Point3D a{0, 0, 0}, b{3, 4, 0};
    EXPECT_NEAR(euclidean_distance_sq(a, b), 25.0, 1e-9);
    EXPECT_NEAR(euclidean_distance(a, b), 5.0, 1e-9);
}

TEST_CASE(Distance_SamePoint) {
    Point3D a{1.5, 2.5, 3.5};
    EXPECT_NEAR(euclidean_distance_sq(a, a), 0.0, 1e-9);
}

// ====================================================================
// 主函数
// ====================================================================

int main() {
    std::cout << "==============================\n";
    std::cout << " DetectNode Cluster Test Suite\n";
    std::cout << "==============================\n\n";

    for (const auto& t : get_tests()) {
        std::cout << "[RUN ] " << t.name << "\n";
        int fail_before = g_fail;
        try {
            t.func();
        } catch (const std::exception& e) {
            std::cerr << "  EXCEPTION: " << e.what() << "\n";
            g_fail++;
        }
        if (g_fail == fail_before) {
            std::cout << "[ OK ] " << t.name << "\n";
        } else {
            std::cout << "[FAIL] " << t.name << "\n";
        }
    }

    std::cout << "\n==============================\n";
    std::cout << " Results: " << g_pass << " passed, " << g_fail << " failed"
              << " (" << g_total << " assertions)\n";
    std::cout << "==============================\n";

    return g_fail > 0 ? 1 : 0;
}
