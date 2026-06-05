#include "TrackManager.h"
#include "../TrackRpt/ReportManager.h"
#include <algorithm>

TrackManager::TrackManager(std::shared_ptr<ReportManager> report_mgr, double dt_)
    : id_manager()
    , report_manager(report_mgr)
    , dt(dt_)
    , gate_radius(detect::config::GATE_RADIUS)
    , min_hits_confirm(detect::config::MIN_HITS_CONFIRM)
    , min_hits_report(detect::config::MIN_HITS_REPORT)
    , max_misses(detect::config::MAX_MISSES)
    , global_frame_counter(0)
{}

void TrackManager::processFrame(
    const std::vector<Point3D>& detections,
    long long timestamp_ms)
{
    global_frame_counter++;

    // 重置所有航迹的帧标记
    for (auto& track : tracks) {
        track->has_real_this_frame = false;
    }

    // 标记数组：记录每个检测点是否已被使用
    std::vector<bool> used(detections.size(), false);

    // ========== 第一步：按优先级关联现有航迹 ==========
    // 优先级：REP(2) > CONF(1) > TENT(0)，倒序遍历
    for (int priority = 2; priority >= 0; --priority) {
        for (auto& track : tracks) {
            // 跳过不符合当前优先级的航迹
            if (track->state == TrackState::TERM) continue;

            bool isTargetState = false;
            switch (priority) {
                case 2: isTargetState = (track->state == TrackState::REP ||
                                         track->state == TrackState::COAST); break;
                case 1: isTargetState = (track->state == TrackState::CONF); break;
                case 0: isTargetState = (track->state == TrackState::TENT); break;
            }
            if (!isTargetState) continue;

            // --- 收集波门内的候选检测点 ---
            std::vector<int> candidates;
            for (size_t i = 0; i < detections.size(); ++i) {
                if (!used[i] && track->insideGate(detections[i], this->gate_radius)) {
                    candidates.push_back(static_cast<int>(i));
                }
            }

            // --- 有候选点：择优并关联 ---
            if (!candidates.empty()) {
                int best_candidate_idx = selectBestCandidate(
                    *track, detections, candidates, this->dt);

                track->updateWithReal(detections[best_candidate_idx], this->dt);
                used[best_candidate_idx] = true;  // 标记为已使用

                continue;  // 该航迹本轮处理完毕
            }

            // --- 无候选点：失配处理 ---
            handleMiss(*track);
        }
    }

    // ========== 第二步：清理已终止的航迹 ==========
    cleanupTerminatedTracks();

    // ========== 第三步：为未匹配的检测点创建新航迹 ==========
    createNewTracksForUnusedDetections(detections, used);

    // ========== 第四步：收集上报数据 ==========
    collectReports(timestamp_ms);
}

size_t TrackManager::getActiveTrackCount() const {
    return tracks.size();
}

size_t TrackManager::getTrackCountByState(TrackState state) const {
    size_t count = 0;
    for (const auto& track : tracks) {
        if (track->state == state) {
            count++;
        }
    }
    return count;
}

int TrackManager::selectBestCandidate(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidates,
    double frame_dt)
{
    if (candidates.empty()) {
        return -1;  // 无候选（调用者应提前检查）
    }

    // 根据历史长度选择策略
    if (track.getHistoryCount() < 2) {
        return selectBestCandidate_NearestNeighbor(track, detections, candidates);
    } else {
        return selectBestCandidate_AngleBased(track, detections, candidates, frame_dt);
    }
}

int TrackManager::selectBestCandidate_NearestNeighbor(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidate_indices)
{
    // 防御性编程：空候选列表检查
    if (candidate_indices.empty()) return -1;
    
    int best_idx = candidate_indices[0];
    double min_dist = euclidean_distance(detections[best_idx], track.last_pos);

    for (size_t i = 1; i < candidate_indices.size(); ++i) {
        int idx = candidate_indices[i];
        double dist = euclidean_distance(detections[idx], track.last_pos);
        if (dist < min_dist) {
            min_dist = dist;
            best_idx = idx;
        }
    }
    return best_idx;
}

int TrackManager::selectBestCandidate_AngleBased(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidate_indices,
    double frame_dt)
{
    // 防御性编程：空候选列表检查
    if (candidate_indices.empty()) return -1;
    
    // 1. 计算速度向量
    Point3D velocity = {
        (track.last_pos.x - track.prev_pos.x) / frame_dt,
        (track.last_pos.y - track.prev_pos.y) / frame_dt,
        (track.last_pos.z - track.prev_pos.z) / frame_dt
    };
    double velocity_norm = vector_norm(velocity);

    // 速度接近零时的退化处理
    if (velocity_norm < 1e-6) {
        return selectBestCandidate_NearestNeighbor(track, detections, candidate_indices);
    }

    // 2. 寻找余弦相似度最大的候选点
    int best_idx = candidate_indices[0];
    double max_cosine = -2.0;  // 余弦值范围[-1, 1]，初始化为无效值

    for (size_t i = 0; i < candidate_indices.size(); ++i) {
        int idx = candidate_indices[i];

        Point3D u = {
            detections[idx].x - track.last_pos.x,
            detections[idx].y - track.last_pos.y,
            detections[idx].z - track.last_pos.z
        };
        double u_norm = vector_norm(u);

        if (u_norm < 1e-6) continue;  // 候选点与航迹位置重合

        double cosine_sim = vector_dot(u, velocity) / (u_norm * velocity_norm);

        if (cosine_sim > max_cosine) {
            max_cosine = cosine_sim;
            best_idx = idx;
        }
    }

    return best_idx;
}

void TrackManager::handleMiss(Track& track) {
    if (track.state == TrackState::REP || track.state == TrackState::COAST) {
        // REP/COAST航迹：尝试进入或保持COAST
        if (track.misses < max_misses) {
            if (track.state != TrackState::COAST) {
                track.state = TrackState::COAST;  // REP → COAST
            }
            track.coastPredict(dt);               // 生成外推预测点
            track.misses++;
        } else {
            track.state = TrackState::TERM;       // 失败次数超限 → 终止
        }
    } else {
        // TENT或CONF航迹：简单累加失配计数
        track.misses++;
        if (track.misses >= max_misses) {
            track.state = TrackState::TERM;
        }
    }
}

void TrackManager::cleanupTerminatedTracks() {
    auto it = tracks.begin();
    while (it != tracks.end()) {
        if ((*it)->state == TrackState::TERM) {
            // 回收ID
            id_manager.deallocate((*it)->id);
            // unique_ptr自动释放Track对象内存
            it = tracks.erase(it);
        } else {
            ++it;
        }
    }
}

void TrackManager::createNewTracksForUnusedDetections(
    const std::vector<Point3D>& detections,
    const std::vector<bool>& used)
{
    for (size_t i = 0; i < detections.size(); ++i) {
        if (!used[i]) {  // 未被任何现有航迹关联的检测点
            uint32_t new_id = id_manager.allocate();
            if (new_id != 0) {  // 分配成功
                // 创建新航迹（初始状态自动为TENT）
                tracks.push_back(std::make_unique<Track>(detections[i], new_id));

                // 新创建的航迹：创建即视为首次命中
                tracks.back()->hits = 1;
                tracks.back()->last_real_pos = detections[i];
                tracks.back()->has_real_this_frame = true;
            }
            // new_id == 0时放弃创建（极端罕见）
        }
    }
}

void TrackManager::collectReports(long long timestamp_ms) {
    if (!report_manager) return;  // 安全检查

    // 注意：此处预留了ReportManager的接口
    // 实际的ReportData收集逻辑将在ReportManager实现后完成
    // 当前仅作为空实现，避免编译错误

    for (const auto& track : tracks) {
        // 只上报REP状态且本帧有关联真实点的航迹
        if (track->state == TrackState::REP && track->has_real_this_frame) {
            ReportData report_data;
            report_data.track_id = track->id;
            report_data.frame_index = track->hits;
            report_data.timestamp_ms = timestamp_ms;
            report_data.x = track->last_real_pos.x;
            report_data.y = track->last_real_pos.y;
            report_data.z = track->last_real_pos.z;

            // 交付给ReportManager（CSV写入 + UI回调）
            report_manager->receiveReport(report_data);
        }
    }
}

void TrackManager::reset() {
    // 清除所有航迹
    tracks.clear();
    
    // 重置ID管理器
    id_manager.reset();
    
    // 重置全局帧计数器
    global_frame_counter = 0;
}
