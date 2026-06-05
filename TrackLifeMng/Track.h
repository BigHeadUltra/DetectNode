#ifndef TRACK_H
#define TRACK_H

#include "DetectConfig.h"

/// 航迹类：封装单条航迹的全部状态和行为
/// 职责：状态机维护、位置历史管理、命中/失配统计、波门检查与角度计算
class Track {
public:
    // ===== 核心标识 =====
    uint32_t id;                    // 航迹唯一ID（外部赋值，不可修改）
    TrackState state;               // 当前状态（初始值为TENT）

    // ===== 统计计数器 =====
    int hits;                       // 累计关联的真实点数（≥0，单调递增）
    int misses;                     // 连续失配次数（关联成功时归零）

    // ===== 位置历史（三帧滑动窗口概念）=====
    Point3D last_pos;               // 最新位置（可能是真实点或COAST预测点）
    Point3D prev_pos;               // 上一帧的真实位置（COAST时不更新）
    Point3D last_real_pos;          // 最近一次的真实点位置（用于上报）

    // ===== 帧级别标记 =====
    bool has_real_this_frame;       // 本帧是否关联到了真实点（每帧重置为false）

    /// 构造函数
    /// @param initial_pos 初始位置（创建时的检测点）
    /// @param track_id 航迹唯一ID
    Track(Point3D initial_pos, uint32_t track_id);

    /// 真实点更新：航迹在当前帧成功关联到一个检测点
    /// @param real_pos 真实检测点位置
    /// @param dt 帧间隔（秒）
    void updateWithReal(Point3D real_pos, double dt);

    /// COAST外推预测：用匀速模型预测下一帧位置
    /// @param dt 帧间隔（秒）
    void coastPredict(double dt);

    /// 波门检查：判断候选点是否在航迹的波门范围内
    /// @param pt 候选检测点
    /// @param radius 波门半径（米）
    /// @return true表示在波门内
    bool insideGate(Point3D pt, double radius) const;

    /// 速度夹角计算：返回候选点向量与速度向量的余弦相似度
    /// @param candidate 候选检测点
    /// @param dt 帧间隔（秒）
    /// @return 余弦相似度，值域[-1,1]，历史不足时返回-1.0
    double angleWithVelocity(Point3D candidate, double dt) const;

    /// 获取已存储的真实点数量
    int getHistoryCount() const;

private:
    int history_count;              // 内部计数器：已存储的真实点数量（<2时禁用角度择优）

    /// 状态提升检查：检查是否满足TENT→CONF或CONF→REP的条件
    void checkStatePromotion();
};

#endif // TRACK_H
