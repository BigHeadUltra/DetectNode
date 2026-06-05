#ifndef DETECT_CONFIG_H
#define DETECT_CONFIG_H

#include <cmath>
#include <cstdint>
#include <cassert>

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

/// 欧几里得距离平方（避免开方运算，文档第8节优化）
inline double euclidean_distance_sq(const Point3D& a, const Point3D& b) {
    double dx = a.x - b.x;
    double dy = a.y - b.y;
    double dz = a.z - b.z;
    return dx * dx + dy * dy + dz * dz;
}

/// 欧几里得距离
inline double euclidean_distance(const Point3D& a, const Point3D& b) {
    return std::sqrt(euclidean_distance_sq(a, b));
}

/// 获取点在指定维度的坐标值（0=x, 1=y, 2=z）
inline double get_coord(const Point3D& p, int dim) {
    assert(dim >= 0 && dim <= 2 && "维度索引必须在0-2范围内");
    switch (dim) {
        case 0: return p.x;
        case 1: return p.y;
        case 2: return p.z;
        default: return 0.0;  // 防御性编程，不应执行到此处
    }
}

/// 全局配置参数
namespace detect::config {

/// 默认邻域半径（米）
constexpr double DEFAULT_EPS = 2.0;

/// 默认核心点最小邻域点数
constexpr int DEFAULT_MIN_PTS = 5;

/// 浮点比较容差
constexpr double DISTANCE_TOLERANCE = 1e-9;

/// PCD v0.7 文件头行数
constexpr int PCD_HEADER_LINES = 11;

// ----- 航迹管理模块参数 -----
constexpr double DT = 0.5;              // 帧间隔（秒）
constexpr double MAX_VELOCITY = 20.0;   // 最大速度（m/s）
constexpr double GATE_RADIUS = 10.0;    // 波门半径（米）
constexpr int MIN_HITS_CONFIRM = 5;     // 暂态→确认阈值
constexpr int MIN_HITS_REPORT = 8;      // 确认→上报阈值
constexpr int MAX_MISSES = 5;           // 最大连续失配次数

} // namespace detect::config

// ============================================================
// 航迹管理模块公共类型
// ============================================================

/// 航迹生命周期状态（五态有限状态机）
enum class TrackState : int {
    TENT = 0,   // 暂态，新创建的航迹
    CONF = 1,   // 已确认，满足最低确认阈值
    REP = 2,    // 上报态，可输出给UI展示
    COAST = 3,  // 外推态，匀速预测模式
    TERM = 4    // 终止，待删除
};

/// 上报数据结构（连接TrackLifeMng与ReportManager的桥梁）
struct ReportData {
    uint32_t track_id;       // 航迹ID
    int frame_index;         // 帧序号（从0开始）
    int64_t timestamp_ms;    // 时间戳（毫秒）
    double x, y, z;          // 位置坐标（米）
};

/// 三维向量点积
inline double vector_dot(const Point3D& a, const Point3D& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

/// 向量的欧几里得范数（模长）
/// 使用 std::hypot 避免大数值溢出
inline double vector_norm(const Point3D& v) {
    return std::hypot(v.x, v.y, v.z);
}

/// 向量范数的平方（避免开方运算）
inline double vector_norm_sq(const Point3D& v) {
    return v.x * v.x + v.y * v.y + v.z * v.z;
}

#endif // DETECT_CONFIG_H
