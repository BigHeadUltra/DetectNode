#include <gtest/gtest.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>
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
class ReportManagerTest : public ::testing::Test {
protected:
    std::string temp_dir;
    std::string csv_path;

    void SetUp() override {
        temp_dir = std::filesystem::temp_directory_path().string();
        csv_path = (std::filesystem::path(temp_dir) / "test_tracks.csv").string();

        // 确保测试开始前文件不存在
        std::filesystem::remove(csv_path);
    }

    void TearDown() override {
        // 清理临时文件
        std::filesystem::remove(csv_path);
    }
};

// 测试：构造新文件自动写表头
TEST_F(ReportManagerTest, Constructor_NewFile) {
    {
        ReportManager mgr(csv_path);
        EXPECT_TRUE(mgr.isFileOpen());
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 1u);
    EXPECT_EQ(lines[0], "TrackID,FrameIndex,Timestamp_ms,X,Y,Z");
}

// 测试：已有文件不重复写表头
TEST_F(ReportManagerTest, Constructor_ExistingFile) {
    // 先创建一个有内容的文件
    {
        std::ofstream file(csv_path);
        file << "TrackID,FrameIndex,Timestamp_ms,X,Y,Z\n";
        file << "1,1,1000,1.0,2.0,3.0\n";
    }

    {
        ReportManager mgr(csv_path);
        EXPECT_TRUE(mgr.isFileOpen());
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_GE(lines.size(), 2u);
    EXPECT_EQ(lines[0], "TrackID,FrameIndex,Timestamp_ms,X,Y,Z");
    EXPECT_EQ(lines[1], "1,1,1000,1.0,2.0,3.0");
}

// 测试：正常流程 - CSV 写入 + 回调触发
TEST_F(ReportManagerTest, ReceiveReport_NormalFlow) {
    int callback_count = 0;
    ReportData last_data{};

    {
        ReportManager mgr(csv_path);
        mgr.setUiCallback([&](const ReportData& d) {
            callback_count++;
            last_data = d;
        });

        auto report = make_report(100, 1, 1685577600000LL, 10.5, 20.3, 1.5);
        mgr.receiveReport(report);

        EXPECT_EQ(callback_count, 1);
        EXPECT_EQ(last_data.track_id, 100u);
        EXPECT_EQ(last_data.frame_index, 1);
        EXPECT_DOUBLE_EQ(last_data.x, 10.5);
    }

    // 验证 CSV 内容
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);  // 表头 + 1 行数据
    EXPECT_EQ(lines[1], "100,1,1685577600000,10.5,20.3,1.5");
}

// 测试：无回调时不崩溃
TEST_F(ReportManagerTest, ReceiveReport_NoCallback) {
    {
        ReportManager mgr(csv_path);
        auto report = make_report(200, 5, 1685577600000LL, 1.0, 2.0, 3.0);
        mgr.receiveReport(report);

        EXPECT_EQ(mgr.getTotalReportsProcessed(), 1u);
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
}

// 测试：回调异常不传播
TEST_F(ReportManagerTest, ReceiveReport_CallbackException) {
    {
        ReportManager mgr(csv_path);
        mgr.setUiCallback([](const ReportData&) {
            throw std::runtime_error("Test exception");
        });

        auto report = make_report(300, 1, 1685577600000LL, 1.0, 2.0, 3.0);

        // 不应抛出异常
        EXPECT_NO_THROW(mgr.receiveReport(report));
        EXPECT_EQ(mgr.getTotalReportsProcessed(), 1u);
    }

    // CSV 仍然应该被写入
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
}

// 测试：文件正常打开返回 true
TEST_F(ReportManagerTest, IsFileOpen_ValidFile) {
    ReportManager mgr(csv_path);
    EXPECT_TRUE(mgr.isFileOpen());
}

// 测试：路径无效返回 false
TEST_F(ReportManagerTest, IsFileOpen_InvalidPath) {
    // 使用不存在的驱动器作为路径
    std::string invalid_path = "Z:\\nonexistent_drive_12345\\dir\\file.csv";
    ReportManager mgr(invalid_path);
    EXPECT_FALSE(mgr.isFileOpen());
}

// 测试：替换回调函数生效
TEST_F(ReportManagerTest, SetUiCallback_ReplaceCallback) {
    int first_callback_count = 0;
    int second_callback_count = 0;

    {
        ReportManager mgr(csv_path);

        // 设置第一个回调
        mgr.setUiCallback([&](const ReportData&) {
            first_callback_count++;
        });

        auto report1 = make_report(1, 1, 1000, 1.0, 2.0, 3.0);
        mgr.receiveReport(report1);

        // 替换为第二个回调
        mgr.setUiCallback([&](const ReportData&) {
            second_callback_count++;
        });

        auto report2 = make_report(2, 1, 2000, 4.0, 5.0, 6.0);
        mgr.receiveReport(report2);

        EXPECT_EQ(first_callback_count, 1);
        EXPECT_EQ(second_callback_count, 1);
    }
}

// 测试：计数统计正确
TEST_F(ReportManagerTest, GetTotalReportsProcessed) {
    {
        ReportManager mgr(csv_path);
        EXPECT_EQ(mgr.getTotalReportsProcessed(), 0u);

        for (int i = 0; i < 10; ++i) {
            auto report = make_report(i, i + 1, i * 1000, 1.0, 2.0, 3.0);
            mgr.receiveReport(report);
        }

        EXPECT_EQ(mgr.getTotalReportsProcessed(), 10u);
    }
}

// 测试：多条数据处理正确
TEST_F(ReportManagerTest, MultipleReports) {
    {
        ReportManager mgr(csv_path);

        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
        mgr.receiveReport(make_report(1, 2, 1500, 1.1, 2.1, 3.1));
        mgr.receiveReport(make_report(2, 1, 1000, 4.0, 5.0, 6.0));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 4u);  // 表头 + 3 行数据
}

// 测试：CSV 格式验证
TEST_F(ReportManagerTest, CSVFormat_VerifyContent) {
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(3847291021, 15, 1685577600000LL, 12.5, -67.8, 1.56));
    }

    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);

    // 验证表头格式
    EXPECT_EQ(lines[0], "TrackID,FrameIndex,Timestamp_ms,X,Y,Z");

    // 验证数据行包含关键字段（不检查浮点精度）
    EXPECT_NE(lines[1].find("3847291021"), std::string::npos);
    EXPECT_NE(lines[1].find(",15,"), std::string::npos);
    EXPECT_NE(lines[1].find("1685577600000"), std::string::npos);
}

// 测试：析构时刷新缓冲区
TEST_F(ReportManagerTest, Destructor_FlushPending) {
    {
        ReportManager mgr(csv_path);
        mgr.receiveReport(make_report(1, 1, 1000, 1.0, 2.0, 3.0));
        // 析构时应该 flush 并关闭文件
    }

    // 验证数据已写入
    auto lines = read_file_lines(csv_path);
    ASSERT_EQ(lines.size(), 2u);
    EXPECT_EQ(lines[1], "1,1,1000,1,2,3");
}

} // namespace
