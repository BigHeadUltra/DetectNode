#include <gtest/gtest.h>
#include "IdManager.h"
#include <set>
#include <vector>

// ===== 基础功能测试 =====

TEST(IdManagerTest, AllocateReturnsNonZero) {
    IdManager mgr;
    uint32_t id = mgr.allocate();
    EXPECT_NE(id, 0u);
}

TEST(IdManagerTest, AllocateUniqueIds) {
    IdManager mgr;
    std::set<uint32_t> ids;

    // 分配100个ID，验证唯一性
    for (int i = 0; i < 100; ++i) {
        uint32_t id = mgr.allocate();
        EXPECT_NE(id, 0u);
        EXPECT_EQ(ids.find(id), ids.end()) << "Duplicate ID allocated: " << id;
        ids.insert(id);
    }
}

TEST(IdManagerTest, ActiveCountAfterAllocation) {
    IdManager mgr;
    EXPECT_EQ(mgr.activeCount(), 0u);

    mgr.allocate();
    EXPECT_EQ(mgr.activeCount(), 1u);

    mgr.allocate();
    EXPECT_EQ(mgr.activeCount(), 2u);

    mgr.allocate();
    EXPECT_EQ(mgr.activeCount(), 3u);
}

TEST(IdManagerTest, IsUsedReturnsTrueForAllocated) {
    IdManager mgr;
    uint32_t id = mgr.allocate();
    EXPECT_TRUE(mgr.isUsed(id));
}

TEST(IdManagerTest, IsUsedReturnsFalseForUnallocated) {
    IdManager mgr;
    // 使用一个不太可能被随机分配到的ID
    EXPECT_FALSE(mgr.isUsed(123456789u));
}

// ===== 回收复用测试 =====

TEST(IdManagerTest, DeallocateReducesActiveCount) {
    IdManager mgr;
    uint32_t id1 = mgr.allocate();
    uint32_t id2 = mgr.allocate();
    EXPECT_EQ(mgr.activeCount(), 2u);

    mgr.deallocate(id1);
    EXPECT_EQ(mgr.activeCount(), 1u);

    mgr.deallocate(id2);
    EXPECT_EQ(mgr.activeCount(), 0u);
}

TEST(IdManagerTest, DeallocatedIdIsNoLongerUsed) {
    IdManager mgr;
    uint32_t id = mgr.allocate();
    EXPECT_TRUE(mgr.isUsed(id));

    mgr.deallocate(id);
    EXPECT_FALSE(mgr.isUsed(id));
}

TEST(IdManagerTest, DeallocateNonExistentIdIsNoOp) {
    IdManager mgr;
    // 回收一个从未分配的ID不应崩溃
    mgr.deallocate(999999u);
    EXPECT_EQ(mgr.activeCount(), 0u);
}

// ===== 批量分配测试 =====

TEST(IdManagerTest, LargeBatchAllocation) {
    IdManager mgr;
    std::set<uint32_t> ids;

    // 分配1000个ID
    for (int i = 0; i < 1000; ++i) {
        uint32_t id = mgr.allocate();
        EXPECT_NE(id, 0u);
        ids.insert(id);
    }

    // 验证所有ID唯一
    EXPECT_EQ(ids.size(), 1000u);
    EXPECT_EQ(mgr.activeCount(), 1000u);
}

// ===== 边界条件测试 =====

TEST(IdManagerTest, AllocateAfterDeallocateCanReuse) {
    IdManager mgr;

    // 分配并回收大量ID
    std::vector<uint32_t> ids;
    for (int i = 0; i < 100; ++i) {
        ids.push_back(mgr.allocate());
    }
    for (uint32_t id : ids) {
        mgr.deallocate(id);
    }

    EXPECT_EQ(mgr.activeCount(), 0u);

    // 再次分配，应该能成功
    uint32_t new_id = mgr.allocate();
    EXPECT_NE(new_id, 0u);
    EXPECT_EQ(mgr.activeCount(), 1u);
}

// ===== main函数 =====

int main(int argc, char** argv) {
    ::testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
