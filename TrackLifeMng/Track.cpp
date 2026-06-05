#include "Track.h"

Track::Track(Point3D initial_pos, uint32_t track_id)
    : id(track_id)
    , state(TrackState::TENT)      // 所有新航迹从暂态开始
    , hits(0)                      // 尚未关联任何点
    , misses(0)
    , last_pos(initial_pos)        // 初始位置设为创建时的检测点
    , prev_pos(initial_pos)        // 预防性设置（避免未初始化）
    , last_real_pos(initial_pos)
    , has_real_this_frame(false)
    , history_count(0)
{}

void Track::updateWithReal(Point3D real_pos, double dt) {
    // 1. 更新位置历史（滑动窗口）
    this->prev_pos = this->last_pos;           // 旧位置退位
    this->last_pos = real_pos;                 // 新位置就位
    this->last_real_pos = real_pos;            // 记录真实点（供上报使用）

    // 2. 更新统计计数器
    this->hits++;                              // 真实点命中+1
    this->misses = 0;                          // 重置失配计数（连续中断）
    this->history_count++;                     // 历史长度+1

    // 3. 设置帧标记
    this->has_real_this_frame = true;

    // 4. 如果当前处于COAST，自动切回REP
    if (this->state == TrackState::COAST) {
        this->state = TrackState::REP;
    }

    // 5. 检查状态提升（TENT→CONF 或 CONF→REP）
    checkStatePromotion();
}

void Track::coastPredict(double dt) {
    if (this->history_count < 2) {
        // 历史不足：无法计算速度，保持在原地
        // 这种情况理论上不应发生（因为history_count<2时航迹应在TENT，
        // 而TENT不会进入COAST）。此处作为防御性编程。
        // 注意：此时last_pos不更新，保持上次的真实位置
        return;
    }

    // 计算上一帧的位移向量（作为速度的代理）
    Point3D displacement = {
        this->last_real_pos.x - this->prev_pos.x,
        this->last_real_pos.y - this->prev_pos.y,
        this->last_real_pos.z - this->prev_pos.z
    };

    // 匀速外推
    Point3D predicted_pos = {
        this->last_real_pos.x + displacement.x,
        this->last_real_pos.y + displacement.y,
        this->last_real_pos.z + displacement.z
    };

    // 更新航迹位置（注意：不更新prev_pos和last_real_pos）
    this->last_pos = predicted_pos;

    // 重要：不增加hits，不设置has_real_this_frame
    // 这些操作仅在updateWithReal中执行
}

bool Track::insideGate(Point3D pt, double radius) const {
    // 使用距离平方比较，避免开方运算，提升性能
    double dist_sq = euclidean_distance_sq(pt, this->last_pos);
    return dist_sq <= radius * radius;
}

double Track::angleWithVelocity(Point3D candidate, double dt) const {
    if (this->history_count < 2) {
        return -1.0;  // 无速度信息，返回无效值
    }
    
    // 防御性编程：dt必须为正数，避免除零或负速度
    if (dt <= 0.0) {
        return -1.0;
    }

    Point3D velocity = {
        (this->last_pos.x - this->prev_pos.x) / dt,
        (this->last_pos.y - this->prev_pos.y) / dt,
        (this->last_pos.z - this->prev_pos.z) / dt
    };

    Point3D u = {
        candidate.x - this->last_pos.x,
        candidate.y - this->last_pos.y,
        candidate.z - this->last_pos.z
    };

    double norm_v = vector_norm(velocity);
    double norm_u = vector_norm(u);

    if (norm_v < 1e-6 || norm_u < 1e-6) {
        return 0.0;  // 退化情况
    }

    return vector_dot(u, velocity) / (norm_u * norm_v);
}

int Track::getHistoryCount() const {
    return history_count;
}

void Track::checkStatePromotion() {
    if (this->state == TrackState::TENT &&
        this->hits >= detect::config::MIN_HITS_CONFIRM) {
        this->state = TrackState::CONF;
    }

    if (this->state == TrackState::CONF &&
        this->hits >= detect::config::MIN_HITS_REPORT) {
        this->state = TrackState::REP;
    }
}
