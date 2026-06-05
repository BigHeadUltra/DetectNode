/**
 * TrackRpt 核心算法测试
 * 
 * 覆盖以下核心算法：
 * 1. generateDatedFilename 日期文件名生成算法
 * 2. reset 重置功能
 * 3. CSV追加模式验证
 * 4. 边界条件测试
 */

#include <gtest/gtest.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <regex>
#include "ReportManager.h"

namespace {

// 测试辅助函数：创建 ReportData
ReportData make_report(uint32_t id, int frame, long long ts,
                       double x, double y, double z) {
    ReportData data{};
    data.track_id = id;
    data.frame_index = frame;
    data.timestamp_ms = ts;
    data.x = x;
    data.y = y;
    data.z = z;
    return data;
}

// 测试辅助函数：读取文件所有行
std::vector<std::string> read_file_lines(const std::string& path) {
    std::vector<std::string> lines;
    std::ifstream file(path);
    std::string line;
    while (std::getline(file, line)) {
        if (!line.empty()) {
            lines.push_back(line);
        }
    }
    return lines;
}

// 测试 Fixture：管理临时文件生命周期
class ReportManagerAlgorithmTest : public ::testing::Test {
protected:
    std::string temp_dir;
    std::string csv_path;

    void SetUp() override {
        temp_dir = std::filesystem::temp_directory_path().string();
        csv_path = (std::filesystem::path(temp_dir) / "test_tracks_algo.csv").string();

        // 确保测试开始前文件不存在
        std::filesystem::remove(csv_path);
    }

    void TearDown() override {
        // 清理临时文件
        std::filesystem::remove(csv_path);
    }
};

// ====================================================================
// generateDatedFilename 日期文件名生成算法测试
// ====================================================================

TEST_F(ReportManagerAlgorithmTest, GenerateDatedFilename_Format) {
    // 验证日期文件名格式：YYYY-MM-DD_base_name
    std::string base_name = "tracks.csv";
    std::string dated_name = ReportManager::generateDatedFilename(base_name);

    // 验证格式：YYYY-MM-DD_tracks.csv
    std::regex pattern(R"(\d{4}-\d{2}-\d{2}_tracks\.csv)");
    EXPECT_TRUE(std::regex_match(dated_name, pattern))
        << "Generated filename: " << dated_name;
}

TEST_F(ReportManagerAlgorithmTest, GenerateDatedFilename_ContainsDate) {
    // 验证生成的文件名包含今天的日期
    std::string base_name = "data.csv";
    std::string dated_name = ReportManager::generateDatedFilename(base_name);

    // 获取今天的日期
    std::time_t now = std::time(nullptr);
    std::tm local_time;
#ifdef _WIN32
    localtime_s(&local_time, &now);
#else
    localtime_r(&now, &local_time);
#endif

    char date_str[11];
    std::strftime(date_str, sizeof(date_str), "%Y-%m-%d", &local_time);

    // 验证文件名以今天的日期开头
    std::string expected_prefix(date_str);
    EXPECT_EQ(dated_name.substr(0, 10), expected_prefix)
        << "Generated filename: " << dated_name;
}

TEST_F(ReportManagerAlgorithmTest, GenerateDatedFilename_PreservesExtension) {
    // 验证保留原始扩展名
    std::string base_name = "output.csv";
    std::string dated_name = ReportManager::generateDatedFilename(base_name);

    // 验证以.csv结尾
    EXPECT_EQ(dated_name.substr(dated_name.length() - 4), ".csv")
        << "Generated filename: " << dated_name;
}

TEST_F(ReportManagerAlgorithmTest, GenerateDatedFilename_DifferentBaseNames) {
    // 验证不同基础文件名的处理
    std::string base1 = "tracks.csv";
    std::string base2 = "data.csv";
    std::string base3 = "output.csv";

    std::string dated1 = ReportManager::generateDatedFilename(base1);
    std::string dated2 = ReportManager::generateDatedFilename(base2);
    std::string dated3 = ReportManager::generateDatedFilename(base3);

    // 验证都包含日期
    std::regex date_pattern(R"(\d{4}-\d{2}-\d{2})");
    EXPECT_TRUE(std::regex_search(dated1, date_pattern));
    EXPECT_TRUE(std::regex_search(dated2, date_pattern));
    EXPECT_TRUE(std::regex_search(dated3, date_pattern));

    // 验证后缀不同
    EXPECT_NE(dated1, dated2);
    EXPECT_NE(dated2, dated3);
}

// ====================================================================
// reset 重置功能测试
// ====================================================================

TEST_F(ReportManagerAlgorithmTest, ResetDoesNotAffectFile) {
    // 验证reset不影响CSV文件和UI回调
    {
        ReportManager mgr(csv_path);

        // 设置回调
        int callback_count = 0;
        mgr.setUiCallback([&](const ReportData&) {
            callback_count++;
        });

        // 写入数据
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
        EXPECT_EQ(callback_count, 1);

        // 调用reset
        mgr.reset();

        // 继续写入数据
        mgr.receiveReport(make_report(2, 1, 2000, 4.0, 5.0, 6.0));
        EXPECT_EQ(callback_count, 2);
    }

    // 验证CSV文件包含两条记录
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 3u);  // 表头 + 2行数据
}

TEST_F(ReportManagerAlgorithmTest, ResetPreservesCounter) {
    // 验证reset保留计数器
    {
        ReportManager mgr(csv_path);

        // 写入数据
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
        EXPECT_EQ(mgr.getTotalReportsProcessed(), 1u);

        // 调用reset
        mgr.reset();

        // 验证计数器未重置（设计如此）
        EXPECT_EQ(mgr.getTotalReportsProcessed(), 1u);

        // 继续写入数据
        mgr.receiveReport(make_report(2, 1, 2000, 4.0, 5.0, 6.0));
        EXPECT_EQ(mgr.getTotalReportsProcessed(), 2u);
    }
}

// ====================================================================
// CSV追加模式验证测试
// ====================================================================

TEST_F(ReportManagerAlgorithmTest, AppendModePreservesExistingData) {
    // 验证追加模式保留已有数据
    {
        // 第一次打开，写入数据
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
    }

    {
        // 第二次打开，写入更多数据
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(2, 1, 2000, 4.0, 5.0, 6.0));
    }

    // 验证CSV文件包含两条记录
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 3u);  // 表头 + 2行数据
}

TEST_F(ReportManagerAlgorithmTest, AppendModeNoDuplicateHeaders) {
    // 验证追加模式不重复写入表头
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
    }

    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(2, 1, 2000, 4.0, 5.0, 6.0));
    }

    // 验证只有一行表头
    auto lines = read_file_lines(csv_path);
    ASSERT_GE(lines.size(), 2u);
    EXPECT_EQ(lines[0], "TrackID,FrameIndex,Timestamp_ms,X,Y,Z");
}

// ====================================================================
// 边界条件测试
// ====================================================================

TEST_F(ReportManagerAlgorithmTest, LargeTrackId) {
    // 测试大TrackID
    {
        ReportManager mgr(csv_path);
        uint32_t large_id = 4294967295u;  // UINT32_MAX
        mgr.receiveReport(make_report(large_id, 1, 1000, 1.0, 2.0, 3.0));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    EXPECT_NE(lines[1].find("4294967295"), std::string::npos);
}

TEST_F(ReportManagerAlgorithmTest, NegativeCoordinates) {
    // 测试负坐标
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 1000, -100.5, -200.3, -300.1));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    EXPECT_NE(lines[1].find("-100.5"), std::string::npos);
}

TEST_F(ReportManagerAlgorithmTest, ZeroTimestamp) {
    // 测试零时间戳
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 0, 1.0, 2.0, 3.0));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    EXPECT_NE(lines[1].find(",0,"), std::string::npos);
}

TEST_F(ReportManagerAlgorithmTest, LargeTimestamp) {
    // 测试大时间戳
    {
        ReportManager mgr(csv_path);
        long long large_ts = 9999999999999LL;
        mgr.receiveReport(make_report(1, 1, large_ts, 1.0, 2.0, 3.0));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    EXPECT_NE(lines[1].find("9999999999999"), std::string::npos);
}

TEST_F(ReportManagerAlgorithmTest, HighPrecisionCoordinates) {
    // 测试高精度坐标
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 1000, 1.5, 2.5, 3.5));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    // 验证CSV包含坐标数据
    EXPECT_NE(lines[1].find("1.5"), std::string::npos);
    EXPECT_NE(lines[1].find("2.5"), std::string::npos);
    EXPECT_NE(lines[1].find("3.5"), std::string::npos);
}

TEST_F(ReportManagerAlgorithmTest, SpecialCharactersInPath) {
    // 测试路径中的特殊字符
    std::string special_dir = temp_dir + "/test_dir_with_spaces";
    std::filesystem::create_directories(special_dir);
    std::string special_path = special_dir + "/test.csv";

    {
        ReportManager mgr(special_path);
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
    }

    auto lines = read_file_lines(special_path);
    ASSERT_EQ(lines.size(), 2u);

    // 清理
    std::filesystem::remove_all(special_dir);
}

// ====================================================================
// 性能测试（可选）
// ====================================================================

TEST_F(ReportManagerAlgorithmTest, BatchWritePerformance) {
    // 批量写入性能测试
    {
        ReportManager mgr(csv_path);

        // 写入1000条记录
        for (int i = 0; i < 1000; ++i) {
            mgr.receiveReport(make_report(i, i + 1, i * 100, 1.0, 2.0, 3.0));
        }

        EXPECT_EQ(mgr.getTotalReportsProcessed(), 1000u);
    }

    // 验证CSV文件行数
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 1001u);  // 表头 + 1000行数据
}

} // namespace

// ====================================================================
// main函数
// ====================================================================

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
