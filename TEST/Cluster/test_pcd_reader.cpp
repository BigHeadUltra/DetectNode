#include <gtest/gtest.h>
#include "Cluster/PCDReader.h"
#include <cmath>
#include <string>

// ========== 读取有效 PCD 文件 ==========
TEST(PCDReaderTest, ReadValidPCD) {
    std::string pcd_dir = TEST_DATA_DIR;
    std::string pcd_path = pcd_dir + "/frame_0000.pcd";

    std::vector<Point3D> points;
    try {
        points = PCDReader::read(pcd_path);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试数据不可用: " << pcd_path;
    }

    // frame_0000.pcd 包含 520 个点（500杂波 + 20目标）
    EXPECT_EQ(points.size(), 520u);
}

// ========== 验证第一个点坐标 ==========
TEST(PCDReaderTest, ReadFirstPoint) {
    std::string pcd_dir = TEST_DATA_DIR;
    std::string pcd_path = pcd_dir + "/frame_0000.pcd";

    std::vector<Point3D> points;
    try {
        points = PCDReader::read(pcd_path);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试数据不可用: " << pcd_path;
    }

    ASSERT_GE(points.size(), 1u);

    // frame_0000.pcd 的第一个点: 7.828333 41.230606 15.306416
    EXPECT_NEAR(points[0].x, 7.828333, 0.001);
    EXPECT_NEAR(points[0].y, 41.230606, 0.001);
    EXPECT_NEAR(points[0].z, 15.306416, 0.001);
}

// ========== 验证最后一个点坐标 ==========
TEST(PCDReaderTest, ReadLastPoint) {
    std::string pcd_dir = TEST_DATA_DIR;
    std::string pcd_path = pcd_dir + "/frame_0000.pcd";

    std::vector<Point3D> points;
    try {
        points = PCDReader::read(pcd_path);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试数据不可用: " << pcd_path;
    }

    ASSERT_EQ(points.size(), 520u);

    // 最后一个点应该存在且坐标为有效数值
    const auto& last = points[519];
    EXPECT_FALSE(std::isnan(last.x));
    EXPECT_FALSE(std::isnan(last.y));
    EXPECT_FALSE(std::isnan(last.z));
}

// ========== 读取不存在的文件 ==========
TEST(PCDReaderTest, ReadNonexistentFile) {
    EXPECT_THROW(
        PCDReader::read("nonexistent_path_12345.pcd"),
        std::runtime_error
    );
}

// ========== 批量读取目录 ==========
TEST(PCDReaderTest, ReadDirectory) {
    std::string pcd_dir = TEST_DATA_DIR;

    std::vector<std::vector<Point3D>> frames;
    try {
        frames = PCDReader::read_directory(pcd_dir);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试目录不可用: " << pcd_dir;
    }

    // 目录下应有 100 帧
    EXPECT_EQ(frames.size(), 100u);

    // 每帧应有 520 个点
    if (!frames.empty()) {
        EXPECT_EQ(frames[0].size(), 520u);
    }
}

// ========== 批量读取限制数量 ==========
TEST(PCDReaderTest, ReadDirectoryWithLimit) {
    std::string pcd_dir = TEST_DATA_DIR;

    std::vector<std::vector<Point3D>> frames;
    try {
        frames = PCDReader::read_directory(pcd_dir, 5);
    } catch (...) {
        GTEST_SKIP() << "PCD 测试目录不可用: " << pcd_dir;
    }

    EXPECT_EQ(frames.size(), 5u);
}

// ========== 读取不存在的目录 ==========
TEST(PCDReaderTest, ReadNonexistentDirectory) {
    EXPECT_THROW(
        PCDReader::read_directory("nonexistent_dir_12345"),
        std::runtime_error
    );
}
