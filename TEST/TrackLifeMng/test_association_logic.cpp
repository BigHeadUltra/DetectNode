#include <gtest/gtest.h>
#include "TrackManager.h"
#include "DetectConfig.h"

// ===== 波门检查测试 =====

TEST(AssociationLogicTest, InsideGateReturnsTrueForClosePoint) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);

    Point3D candidate = {5.0, 0.0, 0.0};
    double gate_radius = 10.0;

    EXPECT_TRUE(track.insideGate(candidate, gate_radius));
}

TEST(AssociationLogicTest, InsideGateReturnsFalseForDistantPoint) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);

    Point3D candidate = {15.0, 0.0, 0.0};
    double gate_radius = 10.0;

    EXPECT_FALSE(track.insideGate(candidate, gate_radius));
}

TEST(AssociationLogicTest, InsideGateAtBoundary) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);

    Point3D candidate = {10.0, 0.0, 0.0};
    double gate_radius = 10.0;

    EXPECT_TRUE(track.insideGate(candidate, gate_radius));
}

// ===== 角度择优测试 =====

TEST(AssociationLogicTest, AngleWithVelocityReturnsNegativeWhenInsufficientHistory) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 只有一个真实点（history_count < 2）
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D candidate = {2.0, 0.0, 0.0};
    double angle = track.angleWithVelocity(candidate, dt);

    EXPECT_LT(angle, 0.0);  // 应返回-1.0
}

TEST(AssociationLogicTest, AngleWithVelocityReturnsHighCosineForAlignedPoint) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 建立沿X轴运动的历史
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {3.0, 0.0, 0.0};
    track.updateWithReal(pos2, dt);

    // 候选点在运动方向上
    Point3D candidate = {5.0, 0.0, 0.0};
    double angle = track.angleWithVelocity(candidate, dt);

    // 余弦相似度应接近1.0
    EXPECT_GT(angle, 0.9);
}

TEST(AssociationLogicTest, AngleWithVelocityReturnsLowCosineForOppositePoint) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 建立沿X轴运动的历史
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {3.0, 0.0, 0.0};
    track.updateWithReal(pos2, dt);

    // 候选点在反方向
    Point3D candidate = {1.0, 0.0, 0.0};
    double angle = track.angleWithVelocity(candidate, dt);

    // 余弦相似度应接近-1.0
    EXPECT_LT(angle, -0.9);
}

// ===== TrackManager 基础功能测试 =====

TEST(AssociationLogicTest, TrackManagerProcessesEmptyDetections) {
    TrackManager mgr;

    // 空帧不应崩溃
    std::vector<Point3D> empty_detections;
    mgr.processFrame(empty_detections, 1000);

    EXPECT_EQ(mgr.getActiveTrackCount(), 0u);
}

TEST(AssociationLogicTest, TrackManagerCreatesNewTracks) {
    TrackManager mgr;

    // 添加一些检测点
    std::vector<Point3D> detections = {
        {1.0, 2.0, 3.0},
        {4.0, 5.0, 6.0},
        {7.0, 8.0, 9.0}
    };
    mgr.processFrame(detections, 1000);

    // 应该为每个检测点创建新航迹
    EXPECT_EQ(mgr.getActiveTrackCount(), 3u);
    EXPECT_EQ(mgr.getTrackCountByState(TrackState::TENT), 3u);
}

TEST(AssociationLogicTest, TrackManagerAssociatesWithExistingTracks) {
    TrackManager mgr;

    // 第一帧：创建航迹
    std::vector<Point3D> frame1 = {
        {1.0, 2.0, 3.0},
        {10.0, 20.0, 30.0}
    };
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 2u);

    // 第二帧：相同位置的检测点应关联到已有航迹
    std::vector<Point3D> frame2 = {
        {1.1, 2.1, 3.1},
        {10.1, 20.1, 30.1}
    };
    mgr.processFrame(frame2, 1500);

    // 航迹数量不应增加（已被关联）
    EXPECT_EQ(mgr.getActiveTrackCount(), 2u);
}

TEST(AssociationLogicTest, TrackManagerHandlesEmptyFrameAfterTracks) {
    TrackManager mgr;

    // 第一帧：创建航迹
    std::vector<Point3D> frame1 = {{1.0, 2.0, 3.0}};
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);

    // 第二帧：空帧
    std::vector<Point3D> empty_frame;
    mgr.processFrame(empty_frame, 1500);

    // 航迹应该仍然存在（misses增加但未达到MAX_MISSES）
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);
}

TEST(AssociationLogicTest, TrackManagerCreatesNewTrackForFarDetection) {
    TrackManager mgr;

    // 第一帧：创建航迹
    std::vector<Point3D> frame1 = {{1.0, 2.0, 3.0}};
    mgr.processFrame(frame1, 1000);
    EXPECT_EQ(mgr.getActiveTrackCount(), 1u);

    // 第二帧：远离的检测点应创建新航迹
    std::vector<Point3D> frame2 = {{100.0, 200.0, 300.0}};
    mgr.processFrame(frame2, 1500);

    // 航迹数量应增加
    EXPECT_EQ(mgr.getActiveTrackCount(), 2u);
}

// ===== 优先级关联测试 =====

TEST(AssociationLogicTest, REPTrackHasHigherPriority) {
    TrackManager mgr;

    // 创建多个航迹并推进到不同状态
    std::vector<Point3D> frame1 = {
        {1.0, 0.0, 0.0},
        {10.0, 0.0, 0.0}
    };
    mgr.processFrame(frame1, 1000);

    // 继续处理多帧，让第一个航迹达到REP状态
    for (int i = 0; i < detect::config::MIN_HITS_REPORT + 5; ++i) {
        std::vector<Point3D> frame = {
            {1.0 + i * 0.1, 0.0, 0.0},
            {10.0, 0.0, 0.0}
        };
        mgr.processFrame(frame, 1000 + i * 500);
    }

    // 验证有航迹达到REP状态
    EXPECT_GT(mgr.getTrackCountByState(TrackState::REP), 0u);
}

// ===== main函数 =====

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
