# 航迹生命管理算法 (Track Life Management)

> **模块路径**: `TrackLifeMng/`  
> **依赖模块**: `Cluster/` (输入源)、`DetectConfig.h` (公共类型)  
> **下游对接**: `TrackRpt/ReportManager` (上报数据)、`UI/` (通过 ReportManager 回调)  
> **版本**: v2.0  
> **状态**: 已实现  

---

## 目录

1. [算法概述](#1-算法概述)
2. [数据定义与公共类型引用](#2-数据定义与公共类型引用)
3. [航迹状态机设计](#3-航迹状态机设计)
4. [关联与匹配逻辑](#4-关联与匹配逻辑)
5. [Track 类详细设计](#5-track-类详细设计)
6. [ID 管理器 (IdManager)](#6-id-管理器-idmanager)
7. [TrackManager 主流程](#7-trackmanager-主流程)
8. [参数配置指南](#8-参数配置指南)
9. [边界条件与异常处理](#9-边界条件与异常处理)
10. [⚠️ 公共类型归属说明](#10-公共类型归属说明)

---

## 1. 算法概述

### 1.1 功能定位

本模块是**多目标跟踪系统 (MTT - Multi-Target Tracking)** 的核心组件，负责：

- **航迹生命周期管理**：从创建、确认、上报到终止的完整状态流转
- **数据关联**：将当前帧检测点分配给已有航迹（贪心匹配策略）
- **外推维持 (Coasting)**：在目标短暂丢失时用匀速模型预测位置，延长航迹寿命
- **ID 分配与回收**：为每条航迹分配唯一标识符，支持资源复用

### 1.2 输入/输出接口

```
┌─────────────┐     vector<Point3D>      ┌──────────────────┐     ReportData[]    ┌──────────┐
│   Cluster    │ ──────────────────────▶ │   TrackManager    │ ───────────────▶  │  Report  │
│  模块输出    │   (每帧簇中心列表)       │   (本模块核心)     │   (上报数据)        │ Manager  │
└─────────────┘                          └──────────────────┘                     └──────────┘
                                                                                         │
                                                                                         ▼
                                                                                    ┌──────────┐
                                                                                    │ CSV文件  │
                                                                                    │ + UI回调 │
                                                                                    └──────────┘
```

#### 输入规格

| 字段 | 类型 | 来源 | 说明 |
|------|------|------|------|
| `detections` | `std::vector<Point3D>` | Cluster 模块输出 | 当前帧的所有检测点（簇中心） |
| `timestamp_ms` | `long long` | 外部时间源 | 当前帧的时间戳（毫秒级 Unix 时间） |

**注意**: 虽然 Cluster 输出的是 `vector<ClusterPoint>`，但本模块仅需位置信息，因此接收基类 `Point3D` 即可。调用方可隐式转换。

#### 输出规格

| 字段 | 类型 | 目标 | 说明 |
|------|------|------|------|
| `ReportData[]` | 上报数据结构数组 | ReportManager / UI | 仅 REP 状态且关联到真实点的航迹 |

### 1.3 算法特点

- **无预测波门**: 波门中心始终为上一帧位置（非预测位置），简化实现
- **五态状态机**: 清晰区分暂态(TENT)、确认(CONF)、上报(REP)、外推(COAST)、终止(TERM)
- **速度方向择优**: 有历史时使用余弦相似度选择最符合运动趋势的候选点
- **COAST 预测不显示**: 外推点仅用于内部状态维持，不输出给 UI

---

## 2. 数据定义与公共类型引用

### 🔗 2.1 已有公共类型（来自 DetectConfig.h）

以下类型已在项目公共头文件中定义，**直接使用，无需重复定义**:

```cpp
// ===== DetectConfig.h 中已有定义 =====

struct Point3D {
    double x = 0.0;  // X 坐标（米），以雷达为原点
    double y = 0.0;  // Y 坐标（米）
    double z = 0.0;  // Z 坐标（米），高度信息
};

struct ClusterPoint : public Point3D {
    int member_count = 0;  // 簇内点数（TrackManager 不使用此字段）
};

inline double euclidean_distance(const Point3D& a, const Point3D& b);
inline double euclidean_distance_sq(const Point3D& a, const Point3D& b);

namespace detect::config {
    constexpr double DEFAULT_EPS = 2.0;      // 聚类邻域半径（米）
    constexpr int DEFAULT_MIN_PTS = 5;       // 聚类最小邻域点数
    constexpr double DISTANCE_TOLERANCE = 1e-9; // 浮点比较容差
}
```

### ✅ 2.2 新增公共类型（已添加至 DetectConfig.h）

以下类型被多个模块共享（TrackLifeMng、UI、未来扩展模块），**已提取到公共头文件**：

#### 2.2.1 航迹状态枚举（已添加至 DetectConfig.h）

```cpp
// ===== DetectConfig.h 中已定义：航迹管理模块段落 =====

/**
 * @enum TrackState
 * @brief 航迹生命周期状态（五态有限状态机）
 * 
 * 状态转换规则详见第 3 章。
 * 此枚举被 TrackLifeMng 和 UI 模块共同使用。
 */
enum class TrackState : int {
    TENT = 0,   // Tentative - 暂态，新创建的航迹，关联次数不足
    CONF = 1,   // Confirmed - 已确认，满足最低确认阈值
    REP = 2,    // Reported - 上报态，可输出给 UI 展示
    COAST = 3,  // Coasting - 外推态（匀速预测模式），仅 REP 可进入
    TERM = 4    // Terminated - 终止，待删除
};
```

#### 2.2.2 向量运算工具函数（已添加至 DetectConfig.h）

```cpp
// ===== DetectConfig.h 中已定义：通用数学工具段落 =====

/**
 * @brief 三维向量点积
 */
inline double vector_dot(const Point3D& a, const Point3D& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

/**
 * @brief 向量的欧几里得范数（模长）
 */
inline double vector_norm(const Point3D& v) {
    return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
}

/**
 * @brief 向量范数的平方（避免开方运算的性能优化版）
 */
inline double vector_norm_sq(const Point3D& v) {
    return v.x * v.x + v.y * v.y + v.z * v.z;
}
```

#### 2.2.3 航迹参数常量（已添加至 DetectConfig.h）

```cpp
namespace detect::config {
    // ... 已有的聚类参数 ...

    // ===== 航迹管理参数（已添加）=====
    
    /** 帧间隔（秒）- 雷达扫描周期 */
    constexpr double DT = 0.5;
    
    /** 目标最大运动速度（m/s）- 用于计算波门半径 */
    constexpr double MAX_VELOCITY = 20.0;
    
    /** 波门半径（米）= MAX_VELOCITY × DT */
    constexpr double GATE_RADIUS = 10.0;
    
    /** 暂态→确认所需的最小连续关联帧数 */
    constexpr int MIN_HITS_CONFIRM = 5;
    
    /** 确认→上报所需的最小连续关联帧数 */
    constexpr int MIN_HITS_REPORT = 8;
    
    /** 最大允许连续失配次数（达到后进入 TERM） */
    constexpr int MAX_MISSES = 5;
}
```

### 📦 2.3 本地数据结构（仅在 TrackLifeMng 内部使用）

以下定义属于本模块私有实现细节，**不应放入公共头文件**：

#### 2.3.1 航迹类 Track（完整定义见第 5 章）

```cpp
class Track {
public:
    uint32_t id;                  // 唯一 ID（由 IdManager 分配）
    TrackState state;             // 当前状态（TENT/CONF/REP/COAST/TERM）
    int hits;                     // 累计关联的真实点数
    int misses;                   // 连续失配次数
    
    // 位置历史记录
    Point3D last_pos;             // 上一帧位置（真实点或 COAST 预测点）
    Point3D prev_pos;             // 上上一帧的真实位置（用于计算速度向量）
    Point3D last_real_pos;        // 最近一次关联的真实点位置
    
    bool has_real_this_frame;     // 当前帧是否已关联到真实点（用于上报判断）
    
    // 构造函数与方法签名（详细实现见第 5 章）
    Track(Point3D initial_pos, uint32_t track_id);
    void updateWithReal(Point3D real_pos, double dt);
    void coastPredict(double dt);
    bool insideGate(Point3D pt, double radius) const;
    double angleWithVelocity(Point3D candidate, double dt) const;
    int getHistoryCount() const;  // 获取已存储的真实点数量（替代直接访问 history_count）
};
```

---

## 3. 航迹状态机设计

### 3.1 状态定义总览

| 状态 | 枚举值 | 含义 | 典型持续时间 | 是否输出给 UI |
|------|--------|------|-------------|--------------|
| **Tentative (暂态)** | `TENT` | 新创建的航迹，关联次数不足 | 1 ~ MIN_HITS_CONFIRM-1 帧 | ❌ 否 |
| **Confirmed (确认)** | `CONF` | 已通过初步确认，但未达上报标准 | MIN_HITS_CONFIRM ~ MIN_HITS_REPORT-1 帧 | ❌ 否 |
| **Reported (上报)** | `REP` | 达到稳定跟踪标准，可输出展示 | 持续稳定跟踪期间 | ✅ 是 |
| **Coasting (外推)** | `COAST` | 目标暂时丢失，使用匀速模型预测 | 1 ~ MAX_MISSES-1 帧 | ❌ 否（预测点隐藏） |
| **Terminated (终止)** | `TERM` | 连续失配超限，等待回收删除 | 1 帧（立即清理） | ❌ 否 |

### 3.2 状态转换规则表

| 当前状态 | 触发事件 | 条件判断 | 目标状态 | 备注 |
|---------|---------|---------|---------|------|
| **TENT** | 关联到真实点 | `hits >= MIN_HITS_CONFIRM` | **CONF** | 满足确认阈值 |
| **TENT** | 失配 | `misses < MAX_MISSES` | 保持 TENT | 仅 misses++ |
| **TENT** | 连续失配 | `misses >= MAX_MISSES` | **TERM** | 删除前最后状态 |
| **CONF** | 关联到真实点 | `hits >= MIN_HITS_REPORT` | **REP** | 进入上报态 |
| **CONF** | 失配 | `misses < MAX_MISSES` | 保持 CONF | 仅 misses++ |
| **CONF** | 连续失配 | `misses >= MAX_MISSES` | **TERM** | 同上 |
| **REP** | 关联到真实点 | （正常更新） | **REP** | 维持上报状态 |
| **REP** | 单次失配 | `misses < MAX_MISSES` | **COAST** | 进入外推预测模式 |
| **REP** | 连续失配超限 | `misses >= MAX_MISSES` | **TERM** | 从 COAST 直接跳转 |
| **COAST** | 重新关联到真实点 | （任一帧成功） | **REP** | 切回上报态，清除预测标志 |
| **COAST** | 继续失配 | `misses < MAX_MISSES` | **COAST** | 继续外推预测 |
| **COAST** | 失配超限 | `misses >= MAX_MISSES` | **TERM** | 终止航迹 |

### 3.3 状态转换 Mermaid 图

```mermaid
stateDiagram-v2
    [*] --> TENT : 创建新航迹\n(未匹配检测点)
    
    TENT --> CONF : hits >= MIN_HITS_CONFIRM\n(默认5帧)
    TENT --> TERM : misses >= MAX_MISSES\n(默认5次)
    
    CONF --> REP : hits >= MIN_HITS_REPORT\n(默认8帧)
    CONF --> TERM : misses >= MAX_MISSES
    
    REP --> COAST : 单次失配\n(misses < MAX_MISSES)
    REP --> TERM : misses >= MAX_MISSES\n(连续失配超限)
    
    COAST --> REP : 重新关联到真实点\n(清除预测标志)
    COAST --> TERM : misses >= MAX_MISSES\n(外推失败)
    
    TERM --> [*] : 回收删除\n(IdManager.deallocate)
```

### 3.4 关键状态转换详解

#### 3.4.1 TENT → CONF（确认转换）

**触发时机**: 航迹在 TENT 状态下累计关联了足够多的真实检测点。

```cpp
// 伪代码示例（位于 TrackManager::processFrame 内）
if (track->state == TrackState::TENT && 
    track->hits >= detect::config::MIN_HITS_CONFIRM) {
    track->state = TrackState::CONF;
    // 注意: hits 计数器不清零，继续累加直到达到 MIN_HITS_REPORT
}
```

**设计意图**: 
- 过滤掉由噪声引起的虚假检测（通常噪声不会持续存在超过 5 帧）
- 保证航迹具有一定的时间稳定性后才进入正式管理流程

#### 3.4.2 CONF → REP（上报转换）

**触发时机**: 确认态航迹继续稳定跟踪，达到更高可靠性标准。

```cpp
if (track->state == TrackState::CONF && 
    track->hits >= detect::config::MIN_HITS_REPORT) {
    track->state = TrackState::REP;
    // 此时航迹开始向 UI 输出数据
}
```

**设计意图**:
- `MIN_HITS_REPORT > MIN_HITS_CONFIRM` 确保只有高可靠性的航迹才对外展示
- 避免频繁创建/销毁航迹导致的 UI 闪烁问题

#### 3.4.3 REP ↔ COAST（外推切换机制）

这是本算法的核心特色之一。当 REP 航迹在某一帧未能关联到任何检测点时：

**进入 COAST (REP → COAST)**:
```cpp
if (track->state == TrackState::REP && /* 无候选检测点 */) {
    if (track->misses < detect::config::MAX_MISSES) {
        track->state = TrackState::COAST;
        track->coastPredict(dt);  // 生成匀速外推虚拟点
        track->misses++;
    } else {
        track->state = TrackState::TERM;  // 失败次数超限
    }
}
```

**退出 COAST (COAST → REP)**:
```cpp
if (track->state == TrackState::COAST && /* 成功关联到真实点 */) {
    track->updateWithReal(real_point, dt);
    track->state = TrackState::REP;  // 自动切回上报态
    track->misses = 0;               // 清除失配计数
    // has_real_this_frame 将在 updateWithReal 内置为 true
}
```

**关键特性**:
- COAST 状态下的预测点**不会**累加 `hits`
- COAST 状态下的预测点**不会**输出给 UI
- COAST 的唯一作用是"维持航迹生命"，等待目标重新出现

---

## 4. 关联与匹配逻辑

### 4.1 波门 (Gate) 设置

#### 4.1.1 波门定义

**波门**是围绕航迹当前位置的一个球形区域，用于筛选可能关联的候选检测点。

| 参数 | 定义 | 默认值 | 来源 |
|------|------|--------|------|
| **波门中心** | 航迹的 `last_pos`（上一帧位置） | 动态更新 | Track.last_pos |
| **波门半径 (R)** | `R = MAX_VELOCITY × DT` | 10.0 m | `detect::config::GATE_RADIUS` |

**重要设计决策**:
- ✅ 使用**上一帧实际位置**作为中心（而非基于速度预测的位置）
- ❌ **不采用预测波门**（简化实现，降低复杂度）
- 这意味着对于高速运动的目标，如果两帧之间位移较大，可能会出现漏检

#### 4.1.2 波门检查方法

```cpp
bool Track::insideGate(Point3D candidate, double gate_radius) const {
    double dist = euclidean_distance(candidate, this->last_pos);
    return dist <= gate_radius;
}
```

### 4.2 单航迹多候选点择优规则

当一条航迹的波门内有多个未被使用的检测点时，需选择最优的一个进行关联。

#### 4.2.1 场景一：航迹历史点数不足（< 2 个真实点）

**择优策略**: 选择**欧氏距离最近**的点

**理由**: 缺乏足够的速度方向信息，无法判断运动趋势，只能假设目标距离变化最小。

```cpp
int selectBestCandidate_NearestNeighbor(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidate_indices
) {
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
```

#### 4.2.2 场景二：有充足历史（≥ 2 个真实点）

**择优策略**: 计算**速度方向与候选点向量的夹角**，选择夹角最小的点（即余弦值最大）

**数学原理**:
- 速度向量: **v** = (`last_pos` - `prev_pos`) / DT
- 候选点向量: **u** = `candidate` - `last_pos`
- 相似度度量: cos(θ) = (**u** · **v**) / (‖**u**‖ × ‖**v**‖)

```cpp
int selectBestCandidate_AngleBased(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidate_indices,
    double dt
) {
    // 1. 计算速度向量
    Point3D velocity = {
        (track.last_pos.x - track.prev_pos.x) / dt,
        (track.last_pos.y - track.prev_pos.y) / dt,
        (track.last_pos.z - track.prev_pos.z) / dt
    };
    double velocity_norm = vector_norm(velocity);
    
    // 速度接近零时的退化处理：回退到最近邻策略
    if (velocity_norm < 1e-6) {
        return selectBestCandidate_NearestNeighbor(track, detections, candidate_indices);
    }
    
    // 2. 寻找余弦相似度最大的候选点
    int best_idx = candidate_indices[0];
    double max_cosine = -2.0;  // 余弦值范围 [-1, 1]，初始化为无效值
    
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
```

**为什么选择角度而非距离?**
- 当目标沿直线运动时，即使距离稍远，只要方向一致就应该是正确的关联
- 纯距离法容易受到邻近目标的干扰（尤其在密集场景下）

### 4.3 全局贪心关联算法（避免重复捕获）

#### 4.3.1 算法思想

- **贪心策略**: 按优先级从高到低处理航迹，先到先得
- **互斥约束**: 一个检测点只能被一条航迹关联
- **优先级排序**: REP/COAST > CONF > TENT（高可靠性航迹优先获得匹配权，COAST 航迹需优先尝试重新关联）

#### 4.3.2 完整伪代码

```cpp
void TrackManager::processFrame(
    const std::vector<Point3D>& detections,
    long long timestamp_ms
) {
    global_frame_counter++;
    
    // 重置所有航迹的帧标记
    for (auto& track : tracks) {
        track->has_real_this_frame = false;
    }
    
    // 标记数组：记录每个检测点是否已被使用
    std::vector<bool> used(detections.size(), false);
    
    // ========== 第一步：按优先级关联现有航迹 ==========
    // 优先级：REP/COAST(2) > CONF(1) > TENT(0)，倒序遍历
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
                    *track, detections, candidates, this->dt
                );
                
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
```

#### 4.3.3 失配处理子程序

```cpp
void TrackManager::handleMiss(Track& track) {
    if (track.state == TrackState::REP || track.state == TrackState::COAST) {
        // REP/COAST 航迹：尝试进入或保持 COAST
        if (track.misses < max_misses) {
            if (track.state != TrackState::COAST) {
                track.state = TrackState::COAST;  // REP → COAST
            }
            track.coastPredict(this->dt);         // 生成外推预测点
            track.misses++;
        } else {
            track.state = TrackState::TERM;       // 失败次数超限 → 终止
        }
    } else {
        // TENT 或 CONF 航迹：简单累加失配计数
        track.misses++;
        if (track.misses >= max_misses) {
            track.state = TrackState::TERM;
        }
    }
}
```

---

## 5. Track 类详细设计

### 5.1 类职责边界

**单一职责**: 封装单条航迹的全部状态和行为，包括：
- 状态机维护
- 位置历史管理（真实点 vs 预测点）
- 命中/失配统计
- 波门检查与角度计算辅助方法

**不属于本类的职责**:
- ❌ 全局关联调度（由 TrackManager 负责）
- ❌ ID 分配（由 IdManager 负责）
- ❌ 数据上报（由 ReportManager 负责）

### 5.2 成员变量详解

```cpp
class Track {
public:
    // ===== 核心标识 =====
    uint32_t id;                    // 航迹唯一 ID（外部赋值，不可修改）
    TrackState state;               // 当前状态（初始值为 TENT）
    
    // ===== 统计计数器 =====
    int hits;                       // 累计关联的真实点数（≥0，单调递增）
    int misses;                     // 连续失配次数（关联成功时归零）
    
    // ===== 位置历史（三帧滑动窗口概念）=====
    Point3D last_pos;               // 最新位置（可能是真实点或 COAST 预测点）
    Point3D prev_pos;               // 上一帧的真实位置（COAST 时不更新）
    Point3D last_real_pos;          // 最近一次的真实点位置（用于上报）
    
    // ===== 帧级别标记 =====
    bool has_real_this_frame;       // 本帧是否关联到了真实点（每帧重置为 false）

    /// 获取已存储的真实点数量（history_count 的只读访问接口）
    int getHistoryCount() const;

private:
    int history_count;              // 内部计数器：已存储的真实点数量（< 2 时禁用角度择优）
};
```

**关键字段语义说明**:

| 字段 | 更新时机 | 用途 |
|------|---------|------|
| `last_pos` | 每次 updateWithReal 或 coastPredict 后 | 波门中心、下一帧关联基准 |
| `prev_pos` | 仅在 updateWithReal 时更新 | 计算速度向量的参考点 |
| `last_real_pos` | 仅在 updateWithReal 时更新 | 上报数据的坐标来源 |
| `has_real_this_frame` | updateWithReal 时置 true；processFrame 开始时置 false | 决定本帧是否产生 ReportData |

### 5.3 构造函数

```cpp
Track::Track(Point3D initial_pos, uint32_t track_id)
    : id(track_id)
    , state(TrackState::TENT)      // 所有新航迹从暂态开始
    , hits(0)                      // 尚未关联任何点（第一个点将在首次 updateWithReal 中计入）
    , misses(0)
    , last_pos(initial_pos)        // 初始位置设为创建时的检测点
    , prev_pos(initial_pos)        // 预防性设置（避免未初始化）
    , last_real_pos(initial_pos)
    , has_real_this_frame(false)
    , history_count(0)
{}
```

**注意**: 构造函数中 `hits=0`，第一次调用 `updateWithReal` 后会递增到 1。

### 5.4 核心方法：真实点更新 (updateWithReal)

**触发条件**: 航迹在当前帧成功关联到一个检测点（经过波门检查和择优后）。

```cpp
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
    
    // 4. 如果当前处于 COAST，自动切回 REP
    if (this->state == TrackState::COAST) {
        this->state = TrackState::REP;
    }
    
    // 5. 检查状态提升（TENT→CONF 或 CONF→REP）
    checkStatePromotion();
}
```

**内部辅助方法：状态提升检查**

```cpp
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
```

### 5.5 核心方法：COAST 外推预测 (coastPredict)

**触发条件**: 
- 仅当航迹处于 REP 或 COAST 状态，且当前帧无可用候选点时调用
- 由 TrackManager.handleMiss() 负责调用

**外推公式（匀速模型）**:
$$\mathbf{P}_{pred} = \mathbf{P}_{last\_real} + (\mathbf{P}_{last\_real} - \mathbf{P}_{prev})$$

即：**预测位置 = 最近真实点 + 最近一次位移向量**

```cpp
void Track::coastPredict(double dt) {
    if (this->history_count < 2) {
        // 历史不足：无法计算速度，保持在原地
        // 这种情况理论上不应发生（因为 history_count<2 时航迹应在 TENT，
        // 而 TENT 不会进入 COAST）。此处作为防御性编程。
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
    
    // 更新航迹位置（注意：不更新 prev_pos 和 last_real_pos）
    this->last_pos = predicted_pos;
    
    // 重要：不增加 hits，不设置 has_real_this_frame
    // 这些操作仅在 updateWithReal 中执行
}
```

**关键语义保证**:
- ✅ 更新 `last_pos`（维持波门中心的连续性）
- ❌ **不更新** `prev_pos`（保留最后一次真实点的历史）
- ❌ **不更新** `last_real_pos`（保持真实点记录不变）
- ❌ **不增加** `hits`（预测点不计入可靠性统计）
- ❌ **不设置** `has_real_this_frame`（确保不产生误报）

### 5.6 辅助方法

#### 5.6.1 波门检查 (insideGate)

```cpp
bool Track::insideGate(Point3D pt, double radius) const {
    double distance = euclidean_distance(pt, this->last_pos);
    return distance <= radius;
}
```

#### 5.6.2 速度夹角计算 (angleWithVelocity)

返回候选点向量与速度向量的**余弦相似度**，值域 [-1, 1]：
- 接近 1：候选点方向与运动方向高度一致
- 接近 -1：候选点方向与运动方向相反
- 接近 0：候选点方向与运动方向垂直

```cpp
double Track::angleWithVelocity(Point3D candidate, double dt) const {
    if (this->history_count < 2) {
        return -1.0;  // 无速度信息，返回无效值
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
```

#### 5.6.3 历史计数访问 (getHistoryCount)

提供对私有成员 `history_count` 的只读访问接口，供 TrackManager 在择优选择时判断是否使用角度策略。

```cpp
int Track::getHistoryCount() const {
    return history_count;
}
```

**设计说明**: `history_count` 为私有成员，外部模块（如 TrackManager）通过此 getter 方法访问，避免直接暴露内部状态。

---

## 6. ID 管理器 (IdManager)

### 6.1 功能定位

为每条航迹分配**全局唯一的 32 位无符号整数 ID**，支持：
- **随机分配**：避免 ID 可预测性（安全性考虑）
- **冲突检测**：通过哈希集合确保唯一性
- **资源回收**：航迹终止时回收 ID 供后续复用

### 6.2 类设计

```cpp
#include <unordered_set>
#include <random>
#include <cstdint>
#include <limits>

class IdManager {
private:
    std::unordered_set<uint32_t> used_ids;  // 已占用 ID 的哈希集合
    
    // 随机数引擎（Mersenne Twister）
    std::mt19937 rng;
    std::uniform_int_distribution<uint32_t> dist;
    
    static constexpr int MAX_RETRY_COUNT = 100;  // 最大冲突重试次数

public:
    /**
     * @brief 构造函数，初始化随机数引擎
     * 使用当前时间作为种子，确保每次运行序列不同
     */
    IdManager() 
        : rng(static_cast<uint32_t>(
              std::chrono::steady_clock::now().time_since_epoch().count()))
        , dist(0, std::numeric_limits<uint32_t>::max())
    {}
    
    /**
     * @brief 分配一个新的唯一 ID
     * @return 成功返回有效 ID (>0)；失败返回 0（极端罕见情况）
     * 
     * 时间复杂度: O(1) 平均情况（哈希查找 O(1)）
     * 最坏情况: O(MAX_RETRY_COUNT) = O(100)
     */
    uint32_t allocate() {
        for (int attempt = 0; attempt < MAX_RETRY_COUNT; ++attempt) {
            uint32_t candidate_id = dist(rng);
            
            if (used_ids.find(candidate_id) == used_ids.end()) {
                used_ids.insert(candidate_id);
                return candidate_id;
            }
        }
        // 理论上几乎不可能执行到这里
        // 只有当 used_ids 占据了 UINT32_MAX 的极大部分时才可能发生
        return 0;  // 分配失败信号
    }
    
    /**
     * @brief 回收一个不再使用的 ID
     * @param id 要释放的航迹 ID
     * 
     * 在 TrackManager 删除 TERM 状态航迹时调用
     */
    void deallocate(uint32_t id) {
        used_ids.erase(id);
    }
    
    /**
     * @brief 重置ID管理器状态，清空所有已分配的ID
     * 在 TrackManager::reset() 时调用
     */
    void reset() {
        used_ids.clear();
    }
    
    /**
     * @brief 查询某个 ID 是否已被占用（调试用）
     */
    bool isUsed(uint32_t id) const {
        return used_ids.find(id) != used_ids.end();
    }
    
    /**
     * @brief 获取当前已使用的 ID 数量（监控用）
     */
    size_t activeCount() const {
        return used_ids.size();
    }
};
```

### 6.3 冲突概率分析

**理论背景**: 在 32 位整数空间（$N = 2^{32} \approx 4.29 \times 10^9$）中随机抽取 $k$ 个 ID。

根据生日悖论近似公式，至少发生一次冲突的概率约为：
$$P(\text{conflict}) \approx 1 - e^{-k^2 / (2N)}$$

| 同时活跃航迹数 $k$ | 冲突概率 | 说明 |
|---------------------|----------|------|
| 1,000 | $\approx 1.16 \times 10^{-7}$ | 几乎不可能 |
| 10,000 | $\approx 1.16 \times 10^{-5}$ | 极低风险 |
| 100,000 | $\approx 0.00116$ | 0.116% |
| 1,000,000 | $\approx 0.116$ | 11.6%（但仍可通过重试解决） |

**结论**: 对于典型的雷达跟踪场景（同时活跃航迹通常 < 1000），100 次重试完全够用。

---

## 7. TrackManager 主流程

### 7.1 类设计概览

```cpp
#include <vector>
#include <memory>
#include "Track.h"
#include "IdManager.h"

// ReportManager 的前置声明（实现在独立文档 trackRpt.md 中）
class ReportManager;

class TrackManager {
public:
    /**
     * @brief 构造函数
     * @param report_mgr 上报管理器的共享指针（可为 nullptr 用于测试）
     * @param dt_ 帧间隔（秒），默认使用 detect::config::DT
     */
    TrackManager(std::shared_ptr<ReportManager> report_mgr = nullptr,
                 double dt_ = detect::config::DT);
    
    /**
     * @brief 处理一帧检测数据（主入口）
     * @param detections 当前帧的所有检测点（来自 Cluster 模块）
     * @param timestamp_ms 时间戳（毫秒级 Unix 时间）
     */
    void processFrame(const std::vector<Point3D>& detections, 
                      long long timestamp_ms);
    
    /**
     * @brief 获取当前活跃航迹数量（监控/调试用）
     */
    size_t getActiveTrackCount() const;
    
    /**
     * @brief 获取指定状态的航迹数量
     */
    size_t getTrackCountByState(TrackState state) const;
    
    /**
     * @brief 重置TrackManager状态，清除所有航迹
     */
    void reset();

private:
    // ===== 成员变量 =====
    std::vector<std::unique_ptr<Track>> tracks;  // 航迹容器（智能指针自动管理内存）
    IdManager id_manager;                         // ID 分配器
    std::shared_ptr<ReportManager> report_manager; // 上报管理器
    
    // 配置参数（从 detect::config 读取默认值，支持运行时覆盖）
    double dt;                                    // 帧间隔
    double gate_radius;                           // 波门半径
    int min_hits_confirm;                         // TENT→CONF 阈值
    int min_hits_report;                          // CONF→REP 阈值
    int max_misses;                               // 最大连续失配次数
    int global_frame_counter;                     // 全局帧序号（单调递增）
    
    // ===== 私有辅助方法 =====
    int selectBestCandidate(const Track& track, 
                            const std::vector<Point3D>& detections,
                            const std::vector<int>& candidates,
                            double frame_dt);
    
    /// 最近邻择优（历史不足时使用）
    int selectBestCandidate_NearestNeighbor(
        const Track& track,
        const std::vector<Point3D>& detections,
        const std::vector<int>& candidate_indices);
    
    /// 角度择优（有足够历史时使用）
    int selectBestCandidate_AngleBased(
        const Track& track,
        const std::vector<Point3D>& detections,
        const std::vector<int>& candidate_indices,
        double dt);
    
    void handleMiss(Track& track);
    void cleanupTerminatedTracks();
    void createNewTracksForUnusedDetections(
        const std::vector<Point3D>& detections, 
        const std::vector<bool>& used
    );
    void collectReports(long long timestamp_ms);
};
```

### 7.2 构造函数实现

```cpp
TrackManager::TrackManager(std::shared_ptr<ReportManager> report_mgr, double dt_)
    // 注意: report_mgr 允许为 nullptr（用于独立测试场景）
    : id_manager()
    , report_manager(report_mgr)
    , dt(dt_)
    , gate_radius(detect::config::GATE_RADIUS)
    , min_hits_confirm(detect::config::MIN_HITS_CONFIRM)
    , min_hits_report(detect::config::MIN_HITS_REPORT)
    , max_misses(detect::config::MAX_MISSES)
    , global_frame_counter(0)
{}
```

### 7.3 processFrame 完整实现（核心算法）

参见第 4.3.2 节的伪代码，此处补充各子步骤的实现细节。

#### 7.3.1 择优选择统一入口

```cpp
int TrackManager::selectBestCandidate(
    const Track& track,
    const std::vector<Point3D>& detections,
    const std::vector<int>& candidates,
    double frame_dt
) {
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
```

#### 7.3.2 清理已终止航迹

```cpp
void TrackManager::cleanupTerminatedTracks() {
    auto it = tracks.begin();
    while (it != tracks.end()) {
        if ((*it)->state == TrackState::TERM) {
            // 回收 ID
            id_manager.deallocate((*it)->id);
            // unique_ptr 自动释放 Track 对象内存
            it = tracks.erase(it);
        } else {
            ++it;
        }
    }
}
```

#### 7.3.3 创建新航迹

```cpp
void TrackManager::createNewTracksForUnusedDetections(
    const std::vector<Point3D>& detections,
    const std::vector<bool>& used
) {
    for (size_t i = 0; i < detections.size(); ++i) {
        if (!used[i]) {  // 未被任何现有航迹关联的检测点
            
            uint32_t new_id = id_manager.allocate();
            if (new_id != 0) {  // 分配成功
                // 创建新航迹（初始状态自动为 TENT）
                tracks.push_back(std::make_unique<Track>(detections[i], new_id));
                
                // 重要：新创建的航迹也需要调用一次 updateWithReal 来记录首个命中
                // 但这里我们已经在构造函数中设置了初始位置
                // 实际的 hits++ 应在下一帧该航迹被关联时发生
                // 或者可以在此处手动设置：
                tracks.back()->hits = 1;  // 创建即视为首次命中
                tracks.back()->last_real_pos = detections[i];
                tracks.back()->has_real_this_frame = true;  // 允许首帧上报（如果满足其他条件）
            }
            // new_id == 0 时放弃创建（极端罕见）
        }
    }
}
```

**设计讨论**: 新航迹是否应该在创建时立即 `hits=1`?
- ✅ **推荐方案**: 是的。因为该检测点是真实的，应该计为第一次命中
- 这样可以在 `MIN_HITS_CONFIRM=5` 时，意味着还需要再关联 4 帧才能确认

#### 7.3.4 收集上报数据

```cpp
void TrackManager::collectReports(long long timestamp_ms) {
    if (!report_manager) return;  // 安全检查
    
    for (const auto& track : tracks) {
        // 只上报 REP 状态且本帧有关联真实点的航迹
        if (track->state == TrackState::REP && track->has_real_this_frame) {
            ReportData report_data;
            report_data.track_id = track->id;
            report_data.frame_index = track->hits;  // 已关联的真实点总数
            report_data.timestamp_ms = timestamp_ms;
            report_data.x = track->last_real_pos.x;
            report_data.y = track->last_real_pos.y;
            report_data.z = track->last_real_pos.z;
            
            // 交付给 ReportManager（CSV写入 + UI回调）
            report_manager->receiveReport(report_data);
        }
    }
}
```

#### 7.3.5 重置方法

```cpp
void TrackManager::reset() {
    // 清除所有航迹
    tracks.clear();
    
    // 重置ID管理器
    id_manager.reset();
    
    // 重置全局帧计数器
    global_frame_counter = 0;
}
```

### 7.4 完整数据流示意（单帧处理时序）

```mermaid
sequenceDiagram
    participant Caller as 外部调用者
    participant TM as TrackManager
    participant T as Track[]
    participant IM as IdManager
    participant RM as ReportManager

    Caller->>TM: processFrame(detections, timestamp)
    
    Note over TM: 第一阶段：关联（REP > CONF > TENT）
    loop 对每条活跃航迹（按优先级）
        TM->>T: insideGate(candidate)
        T-->>TM: bool
        alt 有候选点
            TM->>T: selectBestCandidate()
            T-->>TM: best_index
            TM->>T: updateWithReal(pos, dt)
        else 无候选点
            TM->>T: handleMiss()
            alt REP/COAST
                TM->>T: coastPredict(dt)
                Note over T: 生成预测点<br/>不增加 hits
            else TENT/CONF
                Note over T: 仅 misses++
            end
        end
    end
    
    Note over TM: 第二阶段：清理
    loop 对每条 TERM 航迹
        TM->>IM: deallocate(id)
        TM->>TM: erase(track)
    end
    
    Note over TM: 第三阶段：新建
    loop 对每个未使用检测点
        TM->>IM: allocate()
        IM-->>TM: new_id
        TM->>TM: make_unique<Track>(pos, id)
    end
    
    Note over TM: 第四阶段：上报
    loop 对每条 REP 且 has_real 的航迹
        TM->>RM: receiveReport(ReportData)
        Note over RM: 写入 CSV + 调用 UI callback
    end
    
    TM-->>Caller: 返回（void）
```

---

## 8. 参数配置指南

### 8.1 参数汇总表

| 参数名 | C++ 常量名 | 类型 | 默认值 | 有效范围 | 影响范围 | 调整建议 |
|--------|-----------|------|--------|---------|---------|---------|
| **帧间隔** | `detect::config::DT` | `double` | 0.5 s | 0.1 ~ 2.0 s | 波门半径、速度计算 | 匹配雷达实际扫描周期 |
| **最大速度** | `detect::config::MAX_VELOCITY` | `double` | 20.0 m/s | 5 ~ 50 m/s | 波门大小 | 根据目标类型设定（行人~5，车辆~20，无人机~30） |
| **波门半径** | `detect::config::GATE_RADIUS` | `double` | 10.0 m | 5 ~ 30 m | 关联灵敏度 | 通常 = DT × MAX_VELOCITY，也可手动调整 |
| **确认阈值** | `detect::config::MIN_HITS_CONFIRM` | `int` | 5 帧 | 3 ~ 10 | TENT→CONF 转换 | 值越大越保守（减少虚警） |
| **上报阈值** | `detect::config::MIN_HITS_REPORT` | `int` | 8 帧 | 5 ~ 15 | CONF→REP 转换 | 值越大越稳定（减少闪烁） |
| **最大失配** | `detect::config::MAX_MISSES` | `int` | 5 次 | 3 ~ 10 | TERM 转换 | 值越大越宽容（延长 COAST 期） |

### 8.2 典型应用场景配置示例

#### 8.2.1 低速室内场景（如仓库 AGV 跟踪）

```cpp
namespace detect::config {
    constexpr double DT = 0.2;            // 高频扫描
    constexpr double MAX_VELOCITY = 5.0;  // AGV 最大速度 5m/s
    constexpr double GATE_RADIUS = 1.0;   // 小波门（环境紧凑）
    constexpr int MIN_HITS_CONFIRM = 3;   // 快速确认（低噪声环境）
    constexpr int MIN_HITS_REPORT = 5;    // 快速上报
    constexpr int MAX_MISSES = 3;         // 快速终止（短遮挡容忍）
}
```

#### 8.2.2 高速户外场景（如高速公路车辆跟踪）

```cpp
namespace detect::config {
    constexpr double DT = 0.5;             // 标准雷达频率
    constexpr double MAX_VELOCITY = 40.0;  // 高速车辆可达 40m/s (144km/h)
    constexpr double GATE_RADIUS = 20.0;   // 大波门适应高速度
    constexpr int MIN_HITS_CONFIRM = 5;    // 中等保守
    constexpr int MIN_HITS_REPORT = 10;   // 较高稳定性要求
    constexpr int MAX_MISSES = 8;          // 宽容遮挡（隧道、桥梁等）
}
```

### 8.3 运行时参数覆盖（可选功能）

虽然参数在编译时定义为 `constexpr`，但 `TrackManager` 支持在构造时或运行时覆盖默认值：

```cpp
// 方式一：构造时传入自定义参数（需扩展构造函数签名）
TrackManager mgr(report_mgr, custom_dt);
mgr.setGateRadius(custom_gate_radius);
mgr.setMinHitsConfirm(custom_min_hits);

// 方式二：从配置文件读取（建议实现）
void TrackManager::loadConfig(const std::string& config_json_path) {
    // 解析 JSON 并覆盖成员变量...
}
```

---

## 9. 边界条件与异常处理

### 9.1 空帧处理（无检测点）

**场景**: 某一帧雷达未检测到任何目标（`detections.empty()` 为真）

**预期行为**:
- 所有现有航迹均无法找到候选点
- REP 航迹转入 COAST 并生成预测点
- TENT/CONF 航迹累加 misses
- 达到 MAX_MISSES 的航迹转入 TERM 并在下一次 cleanup 时删除

**代码路径**:
```cpp
// processFrame 中自然处理：candidates 收集循环不执行任何迭代
// 直接进入 handleMiss 分支
```

### 9.2 大量检测点涌入（突发噪声）

**场景**: 某帧检测点数量异常庞大（如电磁干扰导致大量虚假检测）

**潜在影响**:
- 新建大量 TENT 航迹（内存压力）
- 关联计算复杂度上升（O(tracks × detections)）

**缓解措施（可选增强）**:
```cpp
// 在 createNewTracksForUnusedDetections 中添加上限
static constexpr size_t MAX_NEW_TRACKS_PER_FRAME = 50;
size_t new_track_count = 0;
for (...) {
    if (new_track_count >= MAX_NEW_TRACKS_PER_FRAME) {
        logWarning("Too many new tracks created in one frame, skipping rest");
        break;
    }
    // ... 正常创建 ...
    new_track_count++;
}
```

### 9.3 ID 资源耗尽（极端情况）

**场景**: 系统运行极长时间，创建了大量航迹且 IdManager 内部错误导致 ID 泄漏

**症状**: `IdManager::allocate()` 返回 0

**处理方式**:
```cpp
uint32_t new_id = id_manager.allocate();
if (new_id == 0) {
    logError("Failed to allocate track ID - resource exhausted");
    // 选择：跳过该检测点 或 强制清理老旧航迹
    continue;  // 当前方案：跳过
}
```

### 9.4 浮点精度问题

**敏感场景**: 
- `vector_norm()` 接近零时的除法保护
- `euclidean_distance()` 的浮点容差

**防御性编程**:
```cpp
// 在所有涉及除法的地方添加保护
if (velocity_norm < 1e-6) { /* 退化处理 */ }

// 使用已有的 DISTANCE_TOLERANCE 进行比较
if (distance <= gate_radius + detect::config::DISTANCE_TOLERANCE) { /* ... */ }
```

### 9.5 并发安全（多线程环境）

**当前假设**: 单线程串行调用 `processFrame()`

**若需多线程支持**:
- 需要在 `tracks` 容器的读写操作上加锁（`std::mutex`）
- 或者采用**双缓冲**架构：主线程写入，渲染线程读取快照

---

## 10. 公共类型归属说明

本章明确列出哪些定义已放入公共头文件 `DetectConfig.h`，哪些属于本模块内部实现。

### 10.1 已提取到 DetectConfig.h 的内容（✅ 已完成）

以下类型和常量已在 `DetectConfig.h` 中定义，**无需重复定义**：

#### 10.1.1 类型定义

| 名称 | 种类 | 原因 | 跨模块使用者 |
|------|------|------|-------------|
| **`enum class TrackState`** | 枚举 | 被 UI 模块用来决定显示颜色/样式 | TrackLifeMng, UI |
| **`struct ReportData`** | 结构体 | 上报数据的标准格式，连接 Track→UI 的桥梁 | TrackLifeMng, ReportManager, UI |

#### 10.1.2 工具函数

| 名称 | 原因 |
|------|------|
| `vector_dot()` | 通用的三维向量运算，不仅限于航迹模块 |
| `vector_norm()` | 同上 |
| `vector_norm_sq()` | 性能优化版本，避免不必要的 sqrt |

#### 10.1.3 常量配置

| 名称 | 所属命名空间 | 原因 |
|------|------------|------|
| `DT`, `MAX_VELOCITY`, `GATE_RADIUS` | `detect::config` | UI 可能需要展示这些参数或允许用户调整 |
| `MIN_HITS_CONFIRM`, `MIN_HITS_REPORT`, `MAX_MISSES` | `detect::config` | 同上 |

### 10.2 DetectConfig.h 当前组织结构（✅ 已实现）

```cpp
#ifndef DETECT_CONFIG_H
#define DETECT_CONFIG_H

#include <cstdint>
#include <cmath>

// ============================================================
// ★★★ 公共基础类型（全模块共享）★★★
// ============================================================

/**
 * @section base_types 基础几何类型
 * 使用范围：Cluster, TrackLifeMng, UI, 测试代码
 */

struct Point3D {
    double x = 0.0;  // 米
    double y = 0.0;  // 米
    double z = 0.0;  // 米
};

struct ClusterPoint : public Point3D {
    int member_count = 0;
};

/**
 * @section enums 公共枚举
 */

// ----- 航迹管理模块 -----
enum class TrackState : int {
    TENT = 0,   // 暂态
    CONF = 1,   // 确认态
    REP = 2,    // 上报态
    COAST = 3,  // 外推态
    TERM = 4    // 终止态
};

/**
 * @section data_structures 公共数据结构
 */

// ----- 航迹管理模块 -----
struct ReportData {
    uint32_t track_id;       // 航迹 ID
    int frame_index;         // 已关联的真实点总数
    long long timestamp_ms;  // 时间戳
    double x, y, z;          // 位置坐标（米）
};

// ============================================================
// ★★★ 通用数学工具（全模块共享）★★★
// ============================================================

/**
 * @section math_tools 数学工具函数
 * 使用范围：所有需要进行空间计算的模块
 */

inline double euclidean_distance(const Point3D& a, const Point3D& b) {
    double dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return std::sqrt(dx*dx + dy*dy + dz*dz);
}

inline double euclidean_distance_sq(const Point3D& a, const Point3D& b) {
    double dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return dx*dx + dy*dy + dz*dz;
}

inline double vector_dot(const Point3D& a, const Point3D& b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}

inline double vector_norm(const Point3D& v) {
    return std::sqrt(v.x*v.x + v.y*v.y + v.z*v.z);
}

inline double vector_norm_sq(const Point3D& v) {
    return v.x*v.x + v.y*v.y + v.z*v.z;
}

inline double get_coord(const Point3D& p, int dim) {
    switch(dim) {
        case 0: return p.x;
        case 1: return p.y;
        case 2: return p.z;
        default: return 0.0;
    }
}

// ============================================================
// ★★★ 模块特定配置常量 ★★★
// ============================================================

namespace detect::config {

    // ----- 聚类模块参数 -----
    constexpr double DEFAULT_EPS = 2.0;
    constexpr int DEFAULT_MIN_PTS = 5;
    constexpr double DISTANCE_TOLERANCE = 1e-9;
    constexpr int PCD_HEADER_LINES = 11;

    // ----- 航迹管理模块参数 -----
    constexpr double DT = 0.5;              // 帧间隔（秒）
    constexpr double MAX_VELOCITY = 20.0;   // 最大速度（m/s）
    constexpr double GATE_RADIUS = 10.0;    // 波门半径（米）
    constexpr int MIN_HITS_CONFIRM = 5;     // 暂态→确认阈值
    constexpr int MIN_HITS_REPORT = 8;      // 确认→上报阈值
    constexpr int MAX_MISSES = 5;           // 最大连续失配次数

}

#endif // DETECT_CONFIG_H
```

### 10.3 属于本模块内部的定义（不提取）

| 名称 | 类型 | 位置 | 原因 |
|------|------|------|------|
| `class Track` | 类 | `Track.h` | 核心业务实体，仅本模块使用 |
| `class IdManager` | 类 | `IdManager.h` | 内部资源管理，外部无需知晓 |
| `class TrackManager` | 类 | `TrackManager.h` | 模块对外的唯一接口（暴露头文件但不暴露实现细节） |
| `selectBestCandidate_*` 函数 | 自由函数 | `TrackManager.cpp` 或匿名命名空间 | 内部算法细节 |

---

## 附录 A: 术语表

| 术语 | 英文全称 | 含义 |
|------|---------|------|
| **航迹** | Track | 对同一目标的跨帧关联序列 |
| **检测点** | Detection | 单帧内的单个观测位置 |
| **关联** | Association | 将检测点分配给航迹的过程 |
| **失配** | Miss | 航迹在某帧未找到匹配检测点 |
| **波门** | Gate | 以航迹为中心的空间搜索区域 |
| **外推** | Extrapolation (Coasting) | 用历史数据预测当前位置 |
| **命中** | Hit | 成功关联到真实检测点 |
| **暂态** | Tentative | 新建航迹的初始不可靠状态 |
| **确认态** | Confirmed | 通过初步验证的状态 |
| **上报态** | Reported | 可对外输出的成熟状态 |
| **终止态** | Terminated | 等待删除的死亡状态 |

## 附录 B: 文件组织（当前目录结构）

```
TrackLifeMng/
├── trackLifeMng.md          # ← 本文档（算法规格说明书）
├── Track.h                  # Track 类声明
├── Track.cpp                # Track 类实现
├── IdManager.h              # IdManager 类声明（可内联实现）
├── TrackManager.h           # TrackManager 类声明
├── TrackManager.cpp         # TrackManager 类实现
├── trackRpt.md              # 上报管理器文档（独立可迁移）
└── ut/                      # 单元测试
    ├── test_track_state_machine.cpp
    ├── test_association_logic.cpp
    └── test_id_manager.cpp
```

## 附录 C: 参考文献与相关文档

1. **聚类算法文档**: `../Cluster/Cluster.md` — 本模块的数据输入来源说明
2. **UI 接口文档**: `../UI/ui.md` — 下游消费者的接口需求
3. **公共配置头文件**: `../DetectConfig.h` — 共享类型的官方定义
4. **Blackman, S. S., & Popoli, R. (1999).** *Design and Analysis of Modern Tracking Systems* — 多目标跟踪的经典教材（状态机设计与数据关联章节）

---

> **文档维护信息**  
> - **创建日期**: 2026-05-31  
> - **最后更新**: 2026-06-04  
> - **作者**: Algorithm Design Team  
> - **审核状态**: 已实现，文档与代码同步  
> - **下一步**: 持续维护，确保代码变更时文档同步更新
