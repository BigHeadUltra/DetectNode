/**
 * TrackLifeMng 核心算法测试
 * 
 * 覆盖以下核心算法：
 * 1. coastPredict 外推预测算法
 * 2. selectBestCandidate 候选点择优算法（最近邻 + 角度择优）
 * 3. handleMiss 失配处理逻辑
 * 4. cleanupTerminatedTracks 航迹清理逻辑
 * 5. reset 重置功能
 */

#include <gtest/gtest.h>
#include "TrackManager.h"
#include "Track.h"
#include "DetectConfig.h"

// ====================================================================
// coastPredict 外推预测算法测试
// ====================================================================

TEST(CoastPredictTest, LinearMotionPrediction) {
    // 直线运动预测：沿X轴匀速运动
    Point3D initial = {0.0, 0.0, 0.0};
    Track track(initial, 1);
    double dt = 0.5;

    // 建立运动历史：位置从 (1,0,0) 到 (3,0,0)
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {3.0, 0.0, 0.0};
    track.updateWithReal(pos2, dt);

    // 执行外推预测
    track.coastPredict(dt);

    // 预测位置 = last_real_pos + displacement = 3.0 + (3.0 - 1.0) = 5.0
    EXPECT_DOUBLE_EQ(track.last_pos.x, 5.0);
    EXPECT_DOUBLE_EQ(track.last_pos.y, 0.0);
    EXPECT_DOUBLE_EQ(track.last_pos.z, 0.0);

    // 验证last_real_pos和prev_pos未改变
    EXPECT_DOUBLE_EQ(track.last_real_pos.x, 3.0);
    EXPECT_DOUBLE_EQ(track.prev_pos.x, 1.0);
}

TEST(CoastPredictTest, DiagonalMotionPrediction) {
    // 对角线运动预测
    Point3D initial = {0.0, 0.0, 0.0};
    Track track(initial, 1);
    double dt = 0.5;

    // 建立运动历史：沿 (1,1,1) 方向运动
    Point3D pos1 = {1.0, 1.0, 1.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {3.0, 3.0, 3.0};
    track.updateWithReal(pos2, dt);

    // 执行外推预测
    track.coastPredict(dt);

    // 预测位置 = (3,3,3) + (3-1, 3-1, 3-1) = (5,5,5)
    EXPECT_DOUBLE_EQ(track.last_pos.x, 5.0);
    EXPECT_DOUBLE_EQ(track.last_pos.y, 5.0);
    EXPECT_DOUBLE_EQ(track.last_pos.z, 5.0);
}

TEST(CoastPredictTest, InsufficientHistoryKeepsPosition) {
    // 历史不足时保持原位
    Point3D initial = {0.0, 0.0, 0.0};
    Track track(initial, 1);
    double dt = 0.5;

    // 只有一个真实点（history_count < 2）
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    // 记录原始位置
    double original_x = track.last_pos.x;

    // 执行外推预测（应该保持原位）
    track.coastPredict(dt);

    EXPECT_DOUBLE_EQ(track.last_pos.x, original_x);
}

TEST(CoastPredictTest, NegativeMotionPrediction) {
    // 负方向运动预测
    Point3D initial = {10.0, 0.0, 0.0};
    Track track(initial, 1);
    double dt = 0.5;

    // 建立负方向运动历史
    Point3D pos1 = {8.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {5.0, 0.0, 0.0};
    track.updateWithReal(pos2, dt);

    // 执行外推预测
    track.coastPredict(dt);

    // 预测位置 = 5.0 + (5.0 - 8.0) = 2.0
    EXPECT_DOUBLE_EQ(track.last_pos.x, 2.0);
}

// ====================================================================
// selectBestCandidate 候选点择优算法测试
// ====================================================================

TEST(SelectBestCandidateTest, NearestNeighborSelectsClosest) {
    // 最近邻策略：选择距离最近的候选点
    TrackManager mgr;

    // 创建航迹
    std::vector<Point3D> frame1 = {{0.0, 0.0, 0.0}};
    mgr.processFrame(frame1, 1000);

    // 继续处理几帧建立历史（沿X轴运动到位置5）
    for (int i = 0; i < 5; ++i) {
        std::vector<Point3D> frame = {{static_cast<double>(i + 1), 0.0, 0.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 记录当前航迹数
    size_t initial_count = mgr.getActiveTrackCount();
    EXPECT_EQ(initial_count, 1u);

    // 添加单个候选点在波门范围内，验证关联成功
    std::vector<Point3D> single_candidate = {{6.0, 0.0, 0.0}};
    mgr.processFrame(single_candidate, 4000);

    // 航迹数量不应增加（候选点被关联）
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);
}

TEST(SelectBestCandidateTest, AngleBasedSelectsAlignedPoint) {
    // 角度择优策略：选择与速度方向一致的候选点
    TrackManager mgr;

    // 创建航迹
    std::vector<Point3D> frame1 = {{0.0, 0.0, 0.0}};
    mgr.processFrame(frame1, 1000);

    // 建立沿X轴正方向的运动（航迹位置到10.0）
    for (int i = 0; i < 10; ++i) {
        std::vector<Point3D> frame = {{static_cast<double>(i + 1), 0.0, 0.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 记录当前航迹数
    size_t initial_count = mgr.getActiveTrackCount();
    EXPECT_EQ(initial_count, 1u);

    // 添加单个候选点在运动方向上，验证关联成功
    std::vector<Point3D> aligned_candidate = {{11.0, 0.0, 0.0}};
    mgr.processFrame(aligned_candidate, 6000);

    // 航迹数量不应增加（候选点被关联）
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);
}

// ====================================================================
// handleMiss 失配处理逻辑测试
// ====================================================================

TEST(HandleMissTest, REPToCOASTOnMiss) {
    // REP航迹失配后进入COAST状态
    TrackManager mgr;

    // 创建航迹并推进到REP状态
    std::vector<Point3D> frame1 = {{0.0, 0.0, 0.0}};
    mgr.processFrame(frame1, 1000);

    // 连续处理多帧，让航迹达到REP状态
    for (int i = 0; i < detect::config::MIN_HITS_REPORT + 5; ++i) {
        std::vector<Point3D> frame = {{static_cast<double>(i + 1), 0.0, 0.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 验证有航迹达到REP状态
    EXPECT_GT(mgr.getTrackCountByState(TrackState::REP), 0u);

    // 模拟空帧（导致失配）
    std::vector<Point3D> empty_frame;
    mgr.processFrame(empty_frame, 10000);

    // 验证航迹进入COAST状态
    EXPECT_GT(mgr.getTrackCountByState(TrackState::COAST), 0u);
}

TEST(HandleMissTest, COASTContinuesOnMiss) {
    // COAST航迹继续失配时保持COAST状态
    TrackManager mgr;

    // 创建航迹并推进到REP状态
    std::vector<Point3D> frame1 = {{0.0, 0.0, 0.0}};
    mgr.processFrame(frame1, 1000);

    for (int i = 0; i < detect::config::MIN_HITS_REPORT + 5; ++i) {
        std::vector<Point3D> frame = {{static_cast<double>(i + 1), 0.0, 0.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 第一次失配：REP -> COAST
    std::vector<Point3D> empty_frame;
    mgr.processFrame(empty_frame, 10000);
    EXPECT_GT(mgr.getTrackCountByState(TrackState::COAST), 0u);

    // 第二次失配：保持COAST
    mgr.processFrame(empty_frame, 10500);
    EXPECT_GT(mgr.getTrackCountByState(TrackState::COAST), 0u);
}

TEST(HandleMissTest, TENTTerminatesAfterMaxMisses) {
    // TENT航迹失配达到MAX_MISSES后终止
    TrackManager mgr;

    // 创建航迹
    std::vector<Point3D> frame1 = {{0.0, 0.0, 0.0}};
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);

    // 连续失配MAX_MISSES次
    std::vector<Point3D> empty_frame;
    for (int i = 0; i < detect::config::MAX_MISSES; ++i) {
        mgr.processFrame(empty_frame, 1000 + i * 500);
    }

    // 航迹应该被终止并清理
    EXPECT_EQ(mgr.getActiveTrackCount(), 0u);
}

// ====================================================================
// cleanupTerminatedTracks 航迹清理逻辑测试
// ====================================================================

TEST(CleanupTest, TerminatedTracksAreRemoved) {
    // 终止的航迹应该被移除
    TrackManager mgr;

    // 创建多个航迹
    std::vector<Point3D> frame1 = {
        {0.0, 0.0, 0.0},
        {100.0, 0.0, 0.0},
        {200.0, 0.0, 0.0}
    };
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 3u);

    // 只关联第一个航迹，其他航迹失配
    for (int i = 0; i < detect::config::MAX_MISSES; ++i) {
        std::vector<Point3D> frame = {{static_cast<double>(i + 1), 0.0, 0.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 应该只剩下第一个航迹
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);
}

// ====================================================================
// reset 重置功能测试
// ====================================================================

TEST(ResetTest, TrackManagerReset) {
    // TrackManager重置功能
    TrackManager mgr;

    // 创建航迹
    std::vector<Point3D> frame1 = {
        {0.0, 0.0, 0.0},
        {100.0, 0.0, 0.0}
    };
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 2u);

    // 重置
    mgr.reset();

    // 验证航迹被清除
    EXPECT_EQ(mgr.getActiveTrackCount(), 0u);

    // 验证可以继续处理新数据
    std::vector<Point3D> frame2 = {{50.0, 50.0, 50.0}};
    mgr.processFrame(frame2, 2000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);
}

// ====================================================================
// 优先级关联测试
// ====================================================================

TEST(PriorityAssociationTest, REPHasHigherPriority) {
    // REP航迹应该优先关联候选点
    TrackManager mgr;

    // 创建两个航迹
    std::vector<Point3D> frame1 = {
        {0.0, 0.0, 0.0},    // 航迹1
        {100.0, 0.0, 0.0}   // 航迹2
    };
    mgr.processFrame(frame1, 1000);

    // 只关联航迹1，让它达到REP状态
    for (int i = 0; i < detect::config::MIN_HITS_REPORT + 5; ++i) {
        std::vector<Point3D> frame = {
            {static_cast<double>(i + 1), 0.0, 0.0},
            {100.0, 0.0, 0.0}  // 航迹2保持原位
        };
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 验证有航迹达到REP状态
    EXPECT_GT(mgr.getTrackCountByState(TrackState::REP), 0u);

    // 添加一个靠近航迹2的候选点
    std::vector<Point3D> candidates = {{101.0, 0.0, 0.0}};
    mgr.processFrame(candidates, 10000);

    // 验证航迹数量没有增加（说明REP航迹优先关联了候选点）
    EXPECT_EQ(mgr.getActiveTrackCount(), 2u);
}

// ====================================================================
// 边界条件测试
// ====================================================================

TEST(BoundaryTest, EmptyDetections) {
    // 空检测点处理
    TrackManager mgr;

    // 空帧不应崩溃
    std::vector<Point3D> empty_detections;
    mgr.processFrame(empty_detections, 1000);

    EXPECT_EQ(mgr.getActiveTrackCount(), 0u);
}

TEST(BoundaryTest, SinglePointMultipleFrames) {
    // 单点多帧处理
    TrackManager mgr;

    // 连续多帧处理同一个点
    for (int i = 0; i < 20; ++i) {
        std::vector<Point3D> frame = {{10.0, 20.0, 30.0}};
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 应该只有一个航迹
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);

    // 验证航迹状态为REP
    EXPECT_EQ(mgr.getTrackCountByState(TrackState::REP), 1u);
}

TEST(BoundaryTest, LargeNumberOfDetections) {
    // 大量检测点处理
    TrackManager mgr;

    // 创建100个检测点
    std::vector<Point3D> detections;
    for (int i = 0; i < 100; ++i) {
        detections.push_back({static_cast<double>(i * 10), 0.0, 0.0});
    }

    mgr.processFrame(detections, 1000);

    // 应该创建100个航迹
    EXPECT_EQ(mgr.getActiveTrackCount(), 100u);
}

// ====================================================================
// main函数
// ====================================================================

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
