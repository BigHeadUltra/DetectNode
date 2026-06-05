#ifndef ID_MANAGER_H
#define ID_MANAGER_H

#include <unordered_set>
#include <random>
#include <chrono>
#include <cstdint>
#include <limits>

/// ID管理器：为每条航迹分配全局唯一的32位无符号整数ID
/// 支持随机分配、冲突检测、资源回收
class IdManager {
public:
    /// 构造函数，初始化随机数引擎
    IdManager()
        : rng(static_cast<uint32_t>(
              std::chrono::steady_clock::now().time_since_epoch().count()))
        , dist(0, std::numeric_limits<uint32_t>::max())
    {}

    /// 分配一个新的唯一ID
    /// @return 成功返回有效ID(>0)；失败返回0（极端罕见情况）
    /// @note ID=0被保留作为无效ID标志，不会分配给任何航迹
    uint32_t allocate() {
        for (int attempt = 0; attempt < MAX_RETRY_COUNT; ++attempt) {
            uint32_t candidate_id = dist(rng);

            // 跳过ID=0，保留作为无效ID标志
            if (candidate_id == 0) continue;
            
            if (used_ids.find(candidate_id) == used_ids.end()) {
                used_ids.insert(candidate_id);
                return candidate_id;
            }
        }
        // 理论上几乎不可能执行到这里
        return 0;  // 分配失败信号
    }

    /// 回收一个不再使用的ID
    /// @param id 要释放的航迹ID
    void deallocate(uint32_t id) {
        used_ids.erase(id);
    }

    /// 重置ID管理器状态，清空所有已分配的ID
    void reset() {
        used_ids.clear();
    }

    /// 查询某个ID是否已被占用（调试用）
    /// @param id 要查询的ID
    /// @return true表示已被占用
    bool isUsed(uint32_t id) const {
        return used_ids.find(id) != used_ids.end();
    }

    /// 获取当前已使用的ID数量（监控用）
    /// @return 活跃ID数量
    size_t activeCount() const {
        return used_ids.size();
    }

private:
    std::unordered_set<uint32_t> used_ids;  // 已占用ID的哈希集合
    std::mt19937 rng;                        // 随机数引擎（Mersenne Twister）
    std::uniform_int_distribution<uint32_t> dist;

    static constexpr int MAX_RETRY_COUNT = 100;  // 最大冲突重试次数
};

#endif // ID_MANAGER_H
