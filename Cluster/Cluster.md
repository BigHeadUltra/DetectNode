# 基于DBSCAN的雷达点云聚类与中心点生成算法说明书

| 属性       | 内容                                   |
| ---------- | -------------------------------------- |
| **文档编号** | ALG-CLUSTER-001                        |
| **版本**   | v2.0                                   |
| **日期**   | 2026-06-04                             |
| **状态**   | 正式发布                               |
| **适用场景** | 雷达单帧三维点云的多目标聚类检测        |

---

## 目录

1. [算法概述](#1-算法概述)
2. [模块结构与数据定义](#2-模块结构与数据定义)
3. [算法流程](#3-算法流程)
4. [代码实现](#4-代码实现)
5. [复杂度分析](#5-复杂度分析)
6. [参数配置指南](#6-参数配置指南)
7. [边界条件与异常处理](#7-边界条件与异常处理)
8. [性能优化策略](#8-性能优化策略)
9. [测试用例示例](#9-测试用例示例)
10. [附录](#10-附录)

---

## 1. 算法概述

### 1.1 功能描述

本算法针对**单帧三维雷达点云**进行基于密度的空间聚类（DBSCAN），自动识别并分离多个空间目标（如无人机群），输出每个目标的代表性位置（簇质心）。算法具备以下特性：

- **无监督学习**：无需预先指定聚类数量
- **噪声过滤**：自动丢弃孤立点和稀疏杂波
- **形状无关**：可识别任意形状的空间分布簇
- **高效加速**：采用 KD-Tree 空间索引优化近邻搜索

### 1.2 输入输出定义

#### 输入

| 参数名     | 类型                     | 必填 | 说明                                                         |
| ---------- | ------------------------ | ---- | ------------------------------------------------------------ |
| `points`   | `std::vector<Point3D>`   | 是   | 单帧点云集合，每个元素为三维空间坐标                          |
| `eps`      | `double`                 | 是   | 邻域半径（米），用于判定点的密度可达性                        |
| `min_pts`  | `int`                   | 是   | 构成核心点的最少邻域点数（含自身）                            |

#### 输出（`run()` 简化接口）

| 参数名     | 类型                       | 说明                                           |
| ---------- | -------------------------- | ---------------------------------------------- |
| 返回值     | `std::vector<ClusterPoint>`| 检测到的目标簇列表，每个元素为簇质心及成员统计 |

#### 输出（`run_full()` 完整接口）

| 字段名        | 类型                       | 说明                                                        |
| ------------- | -------------------------- | ----------------------------------------------------------- |
| `centroids`   | `std::vector<ClusterPoint>`| 簇质心列表（同上）                                          |
| `point_labels`| `std::vector<int>`        | 每个输入点对应的簇编号（`-1`=噪声/未归属, `≥0`=所属簇ID） |

### 1.3 核心参数语义

| 参数     | 物理含义                                                     | 典型取值范围 | 默认值  |
| -------- | ------------------------------------------------------------ | ------------ | ------- |
| `eps`    | 同一目标内两点间的最大允许距离（应大于目标内部点间距，小于目标间最小间隔） | 1.5 ~ 3.0 m  | 2.0     |
| `min_pts` | 判定为核心点的最低密度阈值（应小于单个目标的最小有效点数）         | 5 ~ 10       | 5       |

> 默认值定义于 `DetectConfig.h` 的 `detect::config` 命名空间：`DEFAULT_EPS = 2.0`，`DEFAULT_MIN_PTS = 5`。

---

## 2. 模块结构与数据定义

### 2.1 模块文件组成

Cluster 模块位于 `Cluster/` 目录下，核心文件包括：

| 文件          | 职责                                          |
| ------------- | --------------------------------------------- |
| `DBSCAN.h`    | DBSCANResult 结构体、DBSCAN 类声明          |
| `DBSCAN.cpp`  | DBSCAN 类的 4 阶段算法实现                   |
| `KDTree.h`    | 泛型 KD-Tree 模板（`KDTree<Point3D>`）       |

公共类型定义于项目根目录 `DetectConfig.h`。

### 2.2 基础数据类型（DetectConfig.h）

```cpp
/// 三维空间点（基类）
/// 坐标系：原点为雷达探测器位置，单位：米
struct Point3D {
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
};

/// 簇中心点（继承自 Point3D），附带成员统计
struct ClusterPoint : public Point3D {
    int member_count = 0;
};
```

继承关系：

```
┌─────────────────────────────┐
│         Point3D (基类)       │
├─────────────────────────────┤
│  double x                    │
│  double y                    │
│  double z                    │
└──────────────┬──────────────┘
              │ 继承 (public)
┌──────────────▼──────────────┐
│      ClusterPoint (派生类)    │
├─────────────────────────────┤
│  double x          (继承)   │  ← 簇质心X坐标
│  double y          (继承)   │  ← 簇质心Y坐标
│  double z          (继承)   │  ← 簇质心Z坐标
│  int member_count  (新增)   │  ← 原始点聚合数量
└─────────────────────────────┘
```

### 2.3 聚类完整结果类型（DBSCAN.h）

```cpp
/// DBSCAN 完整聚类结果（含质心与逐点标签）
struct DBSCANResult {
    std::vector<ClusterPoint> centroids;   // 簇质心列表
    std::vector<int> point_labels;         // 每个点的簇编号（-1=噪声）
};
```

数据结构可视化：

```
┌─────────────────────────────────────────────┐
│              DBSCANResult                    │
├──────────────────┬──────────────────────────┤
│ centroids         │ point_labels            │
│ (vector<ClusterPoint>) │ (vector<int>, length = N) │
├──────────────────┼──────────────────────────┤
│ [0] CP(x,y,z,n=18)│ [0]  → 0               │
│ [1] CP(x,y,z,n=12)│ [1]  → 0               │ ← 前18个点属于簇0
│                    │ ...                    │
│                    │ [17] → 0               │
│                    │ [18] → 1               │ ← 后12个点属于簇1
│                    │ ...                    │
│                    │ [29] → 1               │
│                    │ [30] → -1              │ ← 第31个点是噪声
└──────────────────┴──────────────────────────┘
```

### 2.4 辅助工具函数（DetectConfig.h）

```cpp
/// 欧几里得距离平方（避免开方运算）
inline double euclidean_distance_sq(const Point3D& a, const Point3D& b);

/// 欧几里得距离
inline double euclidean_distance(const Point3D& a, const Point3D& b);

/// 获取点在指定维度的坐标值（0=x, 1=y, 2=z）
inline double get_coord(const Point3D& p, int dim);
```

### 2.5 全局配置参数（DetectConfig.h → detect::config）

```cpp
namespace detect::config {
    constexpr double DEFAULT_EPS = 2.0;       // 默认邻域半径（米）
    constexpr int DEFAULT_MIN_PTS = 5;        // 默认核心点最小邻域点数
    constexpr double DISTANCE_TOLERANCE = 1e-9;// 浮点比较容差
    constexpr int PCD_HEADER_LINES = 11;       // PCD v0.7 文件头行数
}
```

---

## 3. 算法流程

### 3.1 整体流程图

```mermaid
flowchart TD
    A[输入: 点云 points + eps + min_pts] --> B{前置校验: n==0 或 n<min_pts?}
    B -->|是| C[返回空结果 point_labels 全为 -1]
    B -->|否| D[阶段一: 构建 KD-Tree 空间索引]
    D --> E[阶段二: 遍历所有点，标记核心点 + 缓存邻域]
    E --> F{是否存在未访问的核心点?}
    F -->|是| G[阶段三: 初始化新簇，启动 BFS 扩展]
    G --> H[BFS 遍历邻域点]
    H --> I{当前点是核心点?}
    I -->|是| J[将未访问邻域点加入队列]
    J --> H
    I -->|否| K[仅将自身加入簇（边界点）]
    K --> H
    H --> L{队列为空?}
    L -->|否| H
    L -->|是| F
    F -->|否| M[阶段四: 计算簇质心 + member_count]
    M --> N[构建 point_labels 逐点标签]
    N --> O[返回 DBSCANResult]
```

### 3.2 分阶段详细说明

#### 前置校验（第0步）

| 条件                    | 处理方式                                     |
| ----------------------- | -------------------------------------------- |
| `n == 0`                | 返回空结果，`point_labels` 初始化为空        |
| `n < min_pts`           | 返回空结果，`point_labels.assign(n, -1)`     |

> 代码实现位置：`DBSCAN::run_full()` 开头。

#### 阶段一：构建空间索引

| 步骤 | 操作                           | 目的                       |
| ---- | ------------------------------ | -------------------------- |
| 1.1  | 将输入点云构建为 KD-Tree 结构  | 加速后续半径查询至 O(log N) |

**技术细节**：
- 通过 `std::make_unique<KDTree<Point3D>>(points)` 构建泛型 KD-Tree
- KD-Tree 采用交替分割维度策略（x → y → z 循环），使用 `get_coord()` 获取维度坐标
- 支持半径范围查询（`range_query`）：返回距离 ≤ eps 的所有点索引
- 构建时间复杂度：O(N log N)

> 代码实现位置：`DBSCAN::build_index()`。

#### 阶段二：核心点检测

| 步骤 | 操作                                                       | 输出                     |
| ---- | ---------------------------------------------------------- | ------------------------ |
| 2.1  | 初始化 `is_core_` 为全 `false`，`neighbors_cache_` 调整大小 | 标记数组                 |
| 2.2  | 对每个点 $p_i$ 执行 `kdtree_->range_query(p_i, eps_)`      | 获取邻域点索引集合       |
| 2.3  | 将结果缓存到 `neighbors_cache_[i]`                         | 邻域缓存                 |
| 2.4  | 若 $\|N_i\| \geq$ `min_pts_`，标记 `is_core_[i] = true`    | 核心点布尔数组           |

**核心点定义形式化**：

$$
\text{is\_core}(p_i) \triangleq |\{p_j \in P : d(p_i, p_j) \leq \text{eps}\}| \geq \text{min\_pts}
$$

其中 $d(p_i, p_j)$ 为欧几里得距离：

$$
d(p_i, p_j) = \sqrt{(x_i-x_j)^2 + (y_i-y_j)^2 + (z_i-z_j)^2}
$$

> 代码实现位置：`DBSCAN::detect_core_points()`。

#### 阶段三：BFS 聚类扩展

| 步骤 | 操作                                                         | 条件                       |
| ---- | ------------------------------------------------------------ | -------------------------- |
| 3.1  | 初始化 `visited` 数组为全 `false`                            | -                          |
| 3.2  | 选择一个未被访问的核心点作为种子                             | `!visited[i] && is_core_[i]`|
| 3.3  | 创建新簇（`current_cluster`），种子入 BFS 队列（`std::queue<int>`） | -                        |
| 3.4  | 从队列取出一点，标记为已访问并加入当前簇                     | -                          |
| 3.5  | **若该点为核心点**：将其 `neighbors_cache_` 内所有未访问点加入队列 | `is_core_[idx] == true` |
| 3.6  | **若该点为非核心点**：仅自身加入簇（边界点，不继续扩展）     | `is_core_[idx] == false` |
| 3.7  | 重复 3.4~3.6 直到队列为空                                   | -                          |
| 3.8  | 非空簇通过 `std::move` 加入 `clusters` 结果集               | `!current_cluster.empty()`  |

**关键逻辑**：
- 核心点的邻域具有**密度可达性传递**：若 A 是核心点且 B 在 A 的邻域内，B 也是核心点且 C 在 B 的邻域内，则 A、B、C 归属同一簇。
- 非核心点（边界点）被纳入某簇后**不会触发进一步扩展**，但会被标记为已访问以防止重复归属。

> 代码实现位置：`DBSCAN::bfs_cluster_expansion()`。

#### 阶段四：质心计算与结果封装

对于形成的每个簇 $c_j = \{p_{i_1}, p_{i_2}, ..., p_{i_{n_j}}\}$，计算几何中心：

$$
\text{centroid}_j = \left(
\frac{1}{n_j}\sum_{k=1}^{n_j} x_{i_k},\;
\frac{1}{n_j}\sum_{k=1}^{n_j} y_{i_k},\;
\frac{1}{n_j}\sum_{k=1}^{n_j} z_{i_k}
\right)
$$

封装为 `ClusterPoint` 对象：

| 字段           | 值来源                         |
| -------------- | ------------------------------ |
| `x`, `y`, `z`  | centroid_j 的三个分量           |
| `member_count` | $n_j$（簇内原始点数量）         |

**防御性编程**：空簇（`n == 0`）直接跳过，避免除零错误。

> 代码实现位置：`DBSCAN::compute_centroids()`。

#### 逐点标签构建

在 `run_full()` 中，质心计算完成后，构建 `point_labels`：
1. 初始化 `point_labels.assign(n, -1)`（全部标记为噪声）
2. 遍历每个簇 `c`，簇编号为 `c` 的下标，将簇内每个点的 `point_labels[idx] = c`

---

## 4. 代码实现

### 4.1 DBSCAN 类接口（DBSCAN.h）

```cpp
class DBSCAN {
public:
    /// 构造函数
    /// @param eps     邻域半径（米）
    /// @param min_pts 核心点最小邻域点数
    DBSCAN(double eps, int min_pts);

    /// 执行聚类，返回簇质心列表（内部调用 run_full 并提取 centroids）
    std::vector<ClusterPoint> run(const std::vector<Point3D>& points);

    /// 执行聚类，返回完整结果（质心 + 逐点标签）
    DBSCANResult run_full(const std::vector<Point3D>& points);

    /// 获取当前参数值
    double get_eps() const;
    int get_min_pts() const;

private:
    /// 阶段一：构建 KD-Tree 空间索引
    void build_index(const std::vector<Point3D>& points);

    /// 阶段二：核心点检测（range_query + 缓存邻域 + 标记 is_core）
    void detect_core_points(const std::vector<Point3D>& points);

    /// 阶段三：BFS 聚类扩展
    /// @return 每簇的点索引列表
    std::vector<std::vector<int>> bfs_cluster_expansion();

    /// 阶段四：质心计算与结果封装
    std::vector<ClusterPoint> compute_centroids(
        const std::vector<Point3D>& points,
        const std::vector<std::vector<int>>& clusters);

    // 成员变量
    double eps_;
    int min_pts_;
    std::unique_ptr<KDTree<Point3D>> kdtree_;
    std::vector<bool> is_core_;                       // 核心点标记
    std::vector<std::vector<int>> neighbors_cache_;   // 邻域缓存
};
```

### 4.2 `run()` 与 `run_full()` 实现逻辑

```cpp
// run() 仅为 run_full() 的简化包装
std::vector<ClusterPoint> DBSCAN::run(const std::vector<Point3D>& points) {
    return run_full(points).centroids;
}

// run_full() 完整实现
DBSCANResult DBSCAN::run_full(const std::vector<Point3D>& points) {
    DBSCANResult result;
    const int n = static_cast<int>(points.size());

    // 前置校验
    if (n == 0 || n < min_pts_) {
        result.point_labels.assign(n, -1);
        return result;
    }

    // 阶段一~四
    build_index(points);
    detect_core_points(points);
    auto clusters = bfs_cluster_expansion();
    result.centroids = compute_centroids(points, clusters);

    // 构建逐点标签
    result.point_labels.assign(n, -1);
    for (int c = 0; c < static_cast<int>(clusters.size()); ++c) {
        for (int idx : clusters[c]) {
            result.point_labels[idx] = c;
        }
    }

    return result;
}
```

### 4.3 阶段一：构建 KD-Tree

```cpp
void DBSCAN::build_index(const std::vector<Point3D>& points) {
    kdtree_ = std::make_unique<KDTree<Point3D>>(points);
}
```

### 4.4 阶段二：核心点检测

```cpp
void DBSCAN::detect_core_points(const std::vector<Point3D>& points) {
    const int n = static_cast<int>(points.size());
    is_core_.assign(n, false);
    neighbors_cache_.resize(n);

    for (int i = 0; i < n; ++i) {
        neighbors_cache_[i] = kdtree_->range_query(points[i], eps_);
        if (static_cast<int>(neighbors_cache_[i].size()) >= min_pts_) {
            is_core_[i] = true;
        }
    }
}
```

### 4.5 阶段三：BFS 聚类扩展

```cpp
std::vector<std::vector<int>> DBSCAN::bfs_cluster_expansion() {
    const int n = static_cast<int>(is_core_.size());
    std::vector<bool> visited(n, false);
    std::vector<std::vector<int>> clusters;

    for (int i = 0; i < n; ++i) {
        if (visited[i]) continue;
        if (!is_core_[i]) continue;

        std::vector<int> current_cluster;
        std::queue<int> queue;
        queue.push(i);
        visited[i] = true;

        while (!queue.empty()) {
            const int idx = queue.front();
            queue.pop();
            current_cluster.push_back(idx);

            if (is_core_[idx]) {
                for (int nb_idx : neighbors_cache_[idx]) {
                    if (!visited[nb_idx]) {
                        visited[nb_idx] = true;
                        queue.push(nb_idx);
                    }
                }
            }
        }

        if (!current_cluster.empty()) {
            clusters.push_back(std::move(current_cluster));
        }
    }

    return clusters;
}
```

### 4.6 阶段四：质心计算

```cpp
std::vector<ClusterPoint> DBSCAN::compute_centroids(
    const std::vector<Point3D>& points,
    const std::vector<std::vector<int>>& clusters)
{
    std::vector<ClusterPoint> result;
    result.reserve(clusters.size());

    for (const auto& cluster_indices : clusters) {
        const int n = static_cast<int>(cluster_indices.size());
        if (n == 0) continue;

        double sum_x = 0.0, sum_y = 0.0, sum_z = 0.0;
        for (int idx : cluster_indices) {
            sum_x += points[idx].x;
            sum_y += points[idx].y;
            sum_z += points[idx].z;
        }

        ClusterPoint centroid;
        centroid.x = sum_x / n;
        centroid.y = sum_y / n;
        centroid.z = sum_z / n;
        centroid.member_count = n;
        result.push_back(centroid);
    }

    return result;
}
```

### 4.7 API 使用场景对比

| 维度 | `run()` | `run_full()` |
|------|---------|--------------|
| **返回类型** | `std::vector<ClusterPoint>` | `DBSCANResult` |
| **包含信息** | 仅簇质心列表 | 质心列表 + 每个点的簇标签 |
| **适用场景** | 命令行打印、统计摘要 | 可视化着色、噪声高亮、后处理分析 |
| **额外开销** | 无 | O(N) 额外空间存储标签数组 |

**选择建议**：
- 仅需"检测到几个目标、它们在哪里" → 用 `run()`
- 需要"每个点是哪个目标的、哪些是噪声" → 用 `run_full()`

### 4.8 `point_labels` 应用场景

#### 场景一：按簇着色可视化

`point_labels` 可用于 UI 模块中为每个点分配颜色：噪声点使用灰色，每个簇使用唯一颜色。UI 模块对接示例：

```python
# result = dbscan.run_full(points)
# colors = colorize_points(points, result.point_labels)
# right_widget.add_point_cloud("tracking_result", points, colors=colors)
```

#### 场景二：噪声过滤与统计

通过统计 `point_labels` 中 `-1` 的数量即可获取噪声比例和聚类率。

#### 场景三：提取单簇子集（后处理/轨迹跟踪输入）

根据 `point_labels` 过滤指定簇的点云子集，用于下游航迹跟踪算法。

---

## 5. 复杂度分析

### 5.1 时间复杂度

| 阶段                 | 操作                     | 复杂度                | 说明                           |
| -------------------- | ------------------------ | --------------------- | ------------------------------ |
| KD-Tree 构建         | `build_index()`         | O(N log N)            | 一次性构建                     |
| 核心点检测           | N 次 range_query          | O(N · k̄ log N)        | k̄ 为平均邻域大小              |
| BFS 聚类扩展         | 遍历所有点一次           | O(N + E)              | E 为核心点间边数（≤ N²）       |
| 质心计算             | 遍历所有簇内点           | O(N)                  |                                |
| **总计（最优）**     | -                        | **O(N log N)**        | 当邻域规模较小时主导项为建树   |
| **总计（最劣）**     | -                        | **O(N²)**             | 极端情况下退化为暴力搜索       |

### 5.2 空间复杂度

| 存储对象             | 空间占用              | 说明                           |
| -------------------- | --------------------- | ------------------------------ |
| 原始点云             | O(N)                  | 输入数据                       |
| KD-Tree 节点         | O(N)                  | 索引结构（`unique_ptr`）       |
| 标记数组             | O(N)                  | `is_core_`                     |
| 邻域缓存             | O(N × k̄)              | k̄ 为平均邻域大小               |
| 簇存储               | O(N)                  | 最坏情况所有点归为一个簇       |
| **总计**             | **O(N × k̄)**          | 邻域缓存为主要额外开销         |

---

## 6. 参数配置指南

### 6.1 场景参数推荐表

| 场景特征                                     | 推荐_eps (m) | 推荐_min_pts | 调优依据                                  |
| -------------------------------------------- | ------------ | ------------ | ----------------------------------------- |
| 无人机密集点云（10~30点/目标，点距0.5~1m）  | 2.0          | 5~8          | 覆盖单目标全部点，跨目标间隔 >10m         |
| 无人机稀疏点云（5~15点/目标，点距1~2m）     | 3.0          | 3~5          | 适当放宽半径适应稀疏分布                  |
| 高噪声环境（杂波多）                         | 2.0~2.5      | 8~10         | 提高 MinPts 过滤离散噪声                  |
| 低噪声纯净环境                               | 1.5~2.0      | 3~5          | 降低阈值保留弱目标                        |

### 6.2 参数调优原则

1. **Eps 选择依据**：
   - 下界：$\text{Eps} >$ 目标内部最大点间距（确保同目标点能连通）
   - 上界：$\text{Eps} <$ 相邻目标间最小距离的一半（避免跨目标合并）

2. **MinPts 选择依据**：
   - 下界：$\text{MinPts} \geq 3$（二维空间理论最小值，三维可略高）
   - 上界：$\text{MinPts} <$ 单个目标的最小有效点数（避免漏检小目标）

3. **联合调参建议**：
   - 先固定 $\text{MinPts} = 5$，调整 $\text{Eps}$ 使聚类结果合理
   - 若噪声过多，逐步提高 $\text{MinPts}$
   - 若小目标丢失，降低 $\text{MinPts}$ 或微增 $\text{Eps}$

---

## 7. 边界条件与异常处理

| 场景                       | 输入条件                     | 预期行为                     | 返回值                             |
| -------------------------- | ---------------------------- | ---------------------------- | ---------------------------------- |
| 空点云                     | `n == 0`                     | 直接返回，`point_labels` 为空 | `DBSCANResult{[], []}`             |
| 点数不足                   | `n < min_pts`                | 无法形成核心点，提前终止     | `DBSCANResult{[], [-1, -1, ...]}`  |
| 全部为噪声点               | 无核心点存在                 | 无簇形成                     | `DBSCANResult{[], 全-1}`           |
| 单个大簇                   | 所有点密度连通               | 返回单个 ClusterPoint        | `DBSCANResult{[CP(n=N)], ...}`     |
| 全部点均为孤立点           | 所有邻域 < min_pts           | 无核心点，无簇形成           | `DBSCANResult{[], 全-1}`           |
| 极端参数（Eps 过大）       | Eps > 探测范围               | 所有点归为一簇               | `DBSCANResult{[CP(n=N)], ...}`     |
| 极端参数（MinPts 过大）    | MinPts > 最大邻域规模        | 无核心点，无簇形成           | `DBSCANResult{[], 全-1}`           |
| 重复点（完全重合坐标）     | 多点位置相同                 | 正常处理，重合点计入同一邻域 | 正常聚类结果                       |

> `run()` 在上述情况下返回空 `vector<ClusterPoint>`（即 `[]`）。

---

## 8. 性能优化策略

### 8.1 已采用的优化

| 优化手段               | 效果                                         | 实现位置          |
| ---------------------- | -------------------------------------------- | ----------------- |
| **KD-Tree 空间索引**   | 近邻查询从 O(N²) 降至 O(N log N)             | `build_index()`   |
| **邻域结果缓存**       | 避免核心点邻域的重复查询                     | `detect_core_points()` |
| **距离平方比较**       | 避免开方运算，减少浮点计算量（KD-Tree 内部 + `euclidean_distance_sq`） | `DetectConfig.h` / KD-Tree 内部 |
| **BFS 队列扩展**       | 保证每个点仅访问一次                         | `bfs_cluster_expansion()` |
| **`std::move` 转移簇** | 避免簇向量的深拷贝                           | `bfs_cluster_expansion()` |
| **`std::unique_ptr`**   | KD-Tree 生命周期自动管理                     | 成员变量 `kdtree_` |

### 8.2 可选进阶优化

| 优化手段               | 适用场景                                     | 实现复杂度        |
| ---------------------- | -------------------------------------------- | ----------------- |
| **体素网格降采样**     | 点云过于密集时（>10000点/帧）                | 中等             |
| **并行核心点检测**     | 多核 CPU 环境，N > 5000 时收益明显          | 中等             |
| **惰性邻域计算**       | 内存受限环境（按需查询 neighbors）           | 低               |
| **近似近邻搜索**       | 实时性要求极高时（允许少量精度损失）        | 高               |

---

## 9. 测试用例示例

### 9.1 用例一：双无人机标准场景

**输入**：
```
points = [
    # 无人机A（中心约在 (10, 20, 30)，12个点）
    (9.8, 19.9, 29.9), (10.1, 20.1, 30.1), (9.9, 20.0, 30.0),
    (10.2, 19.8, 29.8), (10.0, 20.2, 30.2), (9.7, 19.7, 29.7),
    (10.3, 20.3, 30.3), (9.6, 19.6, 29.6), (10.4, 20.4, 30.4),
    (9.5, 19.5, 29.5), (10.5, 20.5, 30.5), (9.95, 19.95, 29.95),

    # 无人机B（中心约在 (50, 60, 70)，8个点，与A相距 >40m）
    (49.8, 59.9, 69.9), (50.1, 60.1, 70.1), (49.9, 60.0, 70.0),
    (50.2, 59.8, 69.8), (50.0, 60.2, 70.2), (49.7, 59.7, 69.7),
    (50.3, 60.3, 70.3), (49.6, 59.6, 69.6),
]
eps = 2.0
min_pts = 5
```

**预期输出**（`run()`）：
```
[
    ClusterPoint(x≈10.0, y≈20.0, z≈30.0, member_count=12),
    ClusterPoint(x≈50.0, y≈60.0, z≈70.0, member_count=8)
]
```

### 9.2 用例二：含噪声点的场景

**输入**：在上例基础上增加 3 个孤立噪声点
```
+ (100.0, 200.0, 300.0)   # 远离两个簇
+ (-10.0, -20.0, -30.0)   # 反向区域
+ (25.0, 40.0, 50.0)      # 两簇之间的孤点
```

**预期输出**：同用例一（噪声点被自动过滤，`point_labels` 中对应位置为 `-1`）

### 9.3 用例三：空点云

**输入**：`points = []`

**预期输出**：`DBSCANResult{centroids=[], point_labels=[]}`

---

## 10. 附录

### 10.1 术语表

| 术语           | 英文                          | 定义                                                         |
| -------------- | ----------------------------- | ------------------------------------------------------------ |
| 点云           | Point Cloud                   | 由雷达采集的三维空间点集合                                   |
| 核心           | Core Point                    | 邻域内点数 ≥ MinPts 的点，可作为簇扩展种子                   |
| 边界点         | Border Point                  | 位于核心点邻域内但自身不是核心点的点，属于某簇但不扩展       |
| 噪声点         | Noise Point                   | 不属于任何簇的孤立点，`point_labels` 中标记为 -1             |
| 邻域           | Neighborhood                 | 以某点为中心、半径 ≤ Eps 的球形空间内的所有点               |
| 密度直达       | Directly Density-Reachable   | p 在 q 的邻域且 q 是核心点，则 p 密度直达于 q                |
| 密度可达       | Density-Reachable            | 通过一系列密度直达关系连接的两个点                           |
| 簇质心         | Centroid                     | 簇内所有点的算术平均坐标                                    |
| KD-Tree        | K-Dimensional Tree           | 用于高维空间划分的数据结构，支持快速近邻搜索                 |

### 10.2 参考文献

1. Ester, M., et al. (1996). "A density-based algorithm for discovering clusters in large spatial databases with noise." *KDD-96*.
2. Bentley, J. L. (1975). "Multidimensional binary trees used for associative searching." *Communications of the ACM*.
3. Daszykowski, M., et al. (2001). "For projections-based construction of a compromise solution of an optimal set of clusters." *Chemometrics and Intelligent Laboratory Systems*.

### 10.3 版本修订历史

| 版本 | 日期       | 修订内容                                   |
| ---- | ---------- | ------------------------------------------ |
| v1.0 | 2026-05-31 | 初始版本，定义完整算法规格与数据结构契约   |
| v1.1 | 2026-05-31 | 新增 DBSCANResult 完整输出接口文档；补充 run_full() API 签名与伪代码 |
| v2.0 | 2026-06-04 | 严格根据 DBSCAN.h/cpp 代码修订：数据定义改为 C++ struct 定义；伪代码改为与实现一致的 C++ 代码；补充模块文件结构、辅助工具函数、全局配置参数；修正 visited 数组初始化位置（阶段三而非阶段一）；补充 get_eps()/get_min_pts() 访问器；补充前置校验行为细节；补充 std::move/unique_ptr 优化；修正边界条件返回值格式；删除冗余的 TypeScript/Python 代码段 |

---

*文档结束*