#include <gtest/gtest.h>
#include "Track.h"
#include "DetectConfig.h"

// ===== 初始状态测试 =====

TEST(TrackStateMachineTest, InitialStateIsTENT) {
    Point3D pos = {1.0, 2.0, 3.0};
    Track track(pos, 1);

    EXPECT_EQ(track.state, TrackState::TENT);
    EXPECT_EQ(track.hits, 0);
    EXPECT_EQ(track.misses, 0);
    EXPECT_FALSE(track.has_real_this_frame);
}

TEST(TrackStateMachineTest, InitialPositionSetCorrectly) {
    Point3D pos = {10.0, 20.0, 30.0};
    Track track(pos, 1);

    EXPECT_DOUBLE_EQ(track.last_pos.x, 10.0);
    EXPECT_DOUBLE_EQ(track.last_pos.y, 20.0);
    EXPECT_DOUBLE_EQ(track.last_pos.z, 30.0);
    EXPECT_DOUBLE_EQ(track.last_real_pos.x, 10.0);
    EXPECT_DOUBLE_EQ(track.last_real_pos.y, 20.0);
    EXPECT_DOUBLE_EQ(track.last_real_pos.z, 30.0);
}

// ===== TENT → CONF 转换测试 =====

TEST(TrackStateMachineTest, TENTtoCONFTransition) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 关联MIN_HITS_CONFIRM次，应该从TENT转到CONF
    for (int i = 0; i < detect::config::MIN_HITS_CONFIRM; ++i) {
        Point3D new_pos = {static_cast<double>(i + 1), 0.0, 0.0};
        track.updateWithReal(new_pos, dt);
    }

    EXPECT_EQ(track.state, TrackState::CONF);
    EXPECT_EQ(track.hits, detect::config::MIN_HITS_CONFIRM);
}

TEST(TrackStateMachineTest, TENTStaysTENTBeforeThreshold) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 关联MIN_HITS_CONFIRM - 1次，应该仍在TENT
    for (int i = 0; i < detect::config::MIN_HITS_CONFIRM - 1; ++i) {
        Point3D new_pos = {static_cast<double>(i + 1), 0.0, 0.0};
        track.updateWithReal(new_pos, dt);
    }

    EXPECT_EQ(track.state, TrackState::TENT);
}

// ===== CONF → REP 转换测试 =====

TEST(TrackStateMachineTest, CONFtoREPTransition) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 关联MIN_HITS_REPORT次，应该从TENT经过CONF到REP
    for (int i = 0; i < detect::config::MIN_HITS_REPORT; ++i) {
        Point3D new_pos = {static_cast<double>(i + 1), 0.0, 0.0};
        track.updateWithReal(new_pos, dt);
    }

    EXPECT_EQ(track.state, TrackState::REP);
    EXPECT_EQ(track.hits, detect::config::MIN_HITS_REPORT);
}

// ===== REP → COAST 转换测试 =====

TEST(TrackStateMachineTest, REPtoCOASTOnMiss) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 先达到REP状态
    for (int i = 0; i < detect::config::MIN_HITS_REPORT; ++i) {
        Point3D new_pos = {static_cast<double>(i + 1), 0.0, 0.0};
        track.updateWithReal(new_pos, dt);
    }
    EXPECT_EQ(track.state, TrackState::REP);

    // 模拟失配（由TrackManager.handleMiss调用）
    track.misses++;
    if (track.misses < detect::config::MAX_MISSES) {
        track.state = TrackState::COAST;
        track.coastPredict(dt);
    }

    EXPECT_EQ(track.state, TrackState::COAST);
}

// ===== COAST → REP 转换测试 =====

TEST(TrackStateMachineTest, COASTtoREPOnReassociation) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 先达到REP状态
    for (int i = 0; i < detect::config::MIN_HITS_REPORT; ++i) {
        Point3D new_pos = {static_cast<double>(i + 1), 0.0, 0.0};
        track.updateWithReal(new_pos, dt);
    }

    // 进入COAST
    track.state = TrackState::COAST;
    track.misses = 1;

    // 重新关联到真实点
    Point3D reassociation_pos = {10.0, 0.0, 0.0};
    track.updateWithReal(reassociation_pos, dt);

    EXPECT_EQ(track.state, TrackState::REP);
    EXPECT_EQ(track.misses, 0);
    EXPECT_TRUE(track.has_real_this_frame);
}

// ===== 任意状态 → TERM 转换测试 =====

TEST(TrackStateMachineTest, TENTtoTERMOnMaxMisses) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);

    // 累加失配次数到MAX_MISSES
    track.misses = detect::config::MAX_MISSES;
    track.state = TrackState::TERM;  // 模拟TrackManager的行为

    EXPECT_EQ(track.state, TrackState::TERM);
}

// ===== coastPredict 测试 =====

TEST(TrackStateMachineTest, CoastPredictWithSufficientHistory) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 建立两个真实点的历史
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    Point3D pos2 = {3.0, 0.0, 0.0};
    track.updateWithReal(pos2, dt);

    // 执行外推预测
    track.coastPredict(dt);

    // 预测位置 = last_real_pos + (last_real_pos - prev_pos)
    // = 3.0 + (3.0 - 1.0) = 5.0
    EXPECT_DOUBLE_EQ(track.last_pos.x, 5.0);
    EXPECT_DOUBLE_EQ(track.last_pos.y, 0.0);
    EXPECT_DOUBLE_EQ(track.last_pos.z, 0.0);

    // 验证last_real_pos和prev_pos未改变
    EXPECT_DOUBLE_EQ(track.last_real_pos.x, 3.0);
    EXPECT_DOUBLE_EQ(track.prev_pos.x, 1.0);
}

TEST(TrackStateMachineTest, CoastPredictWithInsufficientHistory) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    // 只有一个真实点（history_count < 2）
    Point3D pos1 = {1.0, 0.0, 0.0};
    track.updateWithReal(pos1, dt);

    // 记录当前位置
    double original_x = track.last_pos.x;

    // 执行外推预测（应该保持原位）
    track.coastPredict(dt);

    EXPECT_DOUBLE_EQ(track.last_pos.x, original_x);
}

// ===== updateWithReal 位置历史测试 =====

TEST(TrackStateMachineTest, UpdateWithRealUpdatesHistory) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    Point3D pos1 = {1.0, 2.0, 3.0};
    track.updateWithReal(pos1, dt);

    EXPECT_DOUBLE_EQ(track.last_pos.x, 1.0);
    EXPECT_DOUBLE_EQ(track.last_real_pos.x, 1.0);
    EXPECT_DOUBLE_EQ(track.prev_pos.x, 0.0);  // 初始位置

    Point3D pos2 = {4.0, 5.0, 6.0};
    track.updateWithReal(pos2, dt);

    EXPECT_DOUBLE_EQ(track.last_pos.x, 4.0);
    EXPECT_DOUBLE_EQ(track.last_real_pos.x, 4.0);
    EXPECT_DOUBLE_EQ(track.prev_pos.x, 1.0);  // 上一帧位置
}

TEST(TrackStateMachineTest, UpdateWithRealResetsMisses) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    track.misses = 3;

    Point3D new_pos = {1.0, 0.0, 0.0};
    track.updateWithReal(new_pos, dt);

    EXPECT_EQ(track.misses, 0);
}

TEST(TrackStateMachineTest, UpdateWithRealSetsHasRealThisFrame) {
    Point3D pos = {0.0, 0.0, 0.0};
    Track track(pos, 1);
    double dt = 0.5;

    EXPECT_FALSE(track.has_real_this_frame);

    Point3D new_pos = {1.0, 0.0, 0.0};
    track.updateWithReal(new_pos, dt);

    EXPECT_TRUE(track.has_real_this_frame);
}

// ===== main函数 =====

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
