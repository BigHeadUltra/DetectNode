# 航迹上报管理器 (Report Manager)

> **模块路径**: `TrackRpt/`  
> **上游依赖**: `TrackManager::collectReports()`  
> **下游对接**: UI 显示层 / CSV 持久化存储  
> **版本**: v2.0  
> **状态**: 已实现

---

## 目录

1. [功能概述](#1-功能概述)
2. [数据定义与公共类型引用](#2-数据定义与公共类型引用)
3. [ReportManager 类详细设计](#3-reportmanager-类详细设计)
4. [CSV 文件格式规范](#4-csv-文件格式规范)
5. [UI 回调对接协议](#5-ui-回调对接协议)
6. [与 TrackManager 的集成方式](#6-与-trackmanager-的集成方式)
7. [异常处理与健壮性保障](#7-异常处理与健壮性保障)
8. [⚠️ 迁移指南](#8-迁移指南)

---

## 1. 功能概述

### 1.1 核心职责

本模块作为**航迹数据的输出网关 (Output Gateway)**，负责：

- ✅ **数据持久化**: 将航迹上报数据追加写入 CSV 文件（可用 Excel 直接打开分析）
- ✅ **实时转发**: 通过同步回调函数将数据推送给 UI 层进行可视化展示
- ✅ **格式标准化**: 确保输出数据符合预定义的 `ReportData` 结构

### 1.2 在系统架构中的位置

```
┌──────────────┐     ReportData[]      ┌─────────────────┐     CSV 写入       ┌──────────────┐
│ TrackManager  │ ──────────────────▶  │  ReportManager   │ ───────────────▶  │  *.csv 文件   │
│ (数据生产者)  │                      │  (本模块)        │                  │  (持久化)    │
└──────────────┘                      └────────┬────────┘                  └──────────────┘
                                               │
                                               │ callback(ReportData)
                                               ▼
                                      ┌─────────────────┐
                                      │   UI 展示层      │
                                      │ (实时显示)       │
                                      └─────────────────┘
```

### 1.3 设计原则

| 原则 | 说明 | 实现体现 |
|------|------|---------|
| **单一职责** | 仅负责数据输出，不参与业务逻辑 | 不处理状态机、不执行关联算法 |
| **松耦合** | 通过依赖注入（shared_ptr）接入 TrackManager | 支持替换或禁用上报 |
| **同步调用** | UI 回调采用同步模式（非异步） | 简化实现，避免并发问题 |
| **容错优先** | CSV 写入失败不影响主流程 | try-catch 包裹文件操作 |

---

## 2. 数据定义与公共类型引用

### 🔗 2.1 核心数据结构 ReportData（公共类型）

**⚠️ 重要**: `ReportData` 是跨模块共享的数据容器（TrackLifeMng 输出 ↔ UI 接收），**必须定义在公共头文件 `DetectConfig.h` 中**。

详见 `trackLifeMng.md` 第 10 章"公共类型归属说明"，此处给出完整定义：

```cpp
// ===== DetectConfig.h 中定义（公共类型）=====

/**
 * @struct ReportData
 * @brief 航迹上报数据的标准传输单元
 * 
 * 使用场景：
 * - TrackManager → ReportManager 的内部传递
 * - ReportManager → UI callback 的外部接口
 * - CSV 文件的每一行记录映射
 */
struct ReportData {
    uint32_t track_id;        // 航迹唯一标识符（由 IdManager 分配）
    int frame_index;          // 该航迹的第 N 个上报点（从 1 开始，单调递增）
    long long timestamp_ms;   // 时间戳（毫秒级 Unix Epoch 时间）
    
    // 位置坐标（单位：米，以雷达位置为原点）
    double x;                 // X 坐标（东向）
    double y;                 // Y 坐标（北向）
    double z;                 // Z 坐标（高度）
};
```

#### 字段语义详解

| 字段 | 数据来源 | 更新频率 | 取值范围 | 用途示例 |
|------|---------|---------|---------|---------|
| `track_id` | `Track::id` | 每条航迹唯一 | 0 ~ 2^32-1 | 在 UI 中区分不同目标轨迹 |
| `frame_index` | `Track::hits` | 每次关联真实点时递增 | 1, 2, 3, ... | 计算航迹长度、存活帧数 |
| `timestamp_ms` | 外部传入的参数 | 每帧一次 | ≥ 0 | 时间轴对齐、回放支持 |
| `x, y, z` | `Track::last_real_pos` | 每次关联真实点时更新 | 双精度浮点数 | 绘制目标运动轨迹 |

**关键约束**:
- ⚠️ `frame_index` **不是**全局帧序号（global_frame_counter），而是该航迹自身累积的上报次数
- ⚠️ `x, y, z` 始终是**真实点坐标**（来自 `last_real_pos`），**绝不包含 COAST 预测点的值**

### 📦 2.2 本地私有类型（仅在 ReportManager 内部使用）

以下定义不属于公共范畴，应放在本模块的头文件中：

#### 2.2.1 回调函数类型定义

```cpp
// ===== ReportManager.h 中定义（本地）=====

#include <functional>
#include "DetectConfig.h"  // 引入 ReportData 公共定义

/**
 * @brief UI 回调函数的类型别名
 * 
 * 使用者（如 UI 层）需实现符合此签名的函数/lambda，
 * 并通过 setUiCallback() 注册。
 */
using UiCallback = std::function<void(const ReportData&)>;
```

---

## 3. ReportManager 类详细设计

### 3.1 类声明

```cpp
#include <fstream>
#include <string>
#include <memory>
#include <functional>

class ReportManager {
public:
    /**
     * @brief 构造函数：打开 CSV 文件并准备写入
     * @param csv_file_path CSV 文件路径（支持相对路径和绝对路径）
     * 
     * 行为：
     * - 若父目录不存在，自动创建（使用 std::filesystem::create_directories）
     * - 以追加模式 (ios::app) 打开文件
     * - 若文件为空或不存在（新文件），自动写入表头行
     * - 若文件已存在且有内容，直接在末尾追加（不重复写表头）
     */
    explicit ReportManager(const std::string& csv_file_path);
    
    /**
     * @brief 生成带日期的CSV文件名
     * @param base_name 基础文件名（如 "tracks.csv"）
     * @return 带日期前缀的文件名（如 "2026-05-31_tracks.csv"）
     * 
     * 静态方法，可在构造 ReportManager 之前调用以生成文件路径。
     */
    static std::string generateDatedFilename(const std::string& base_name);
    
    /**
     * @brief 析构函数：关闭文件流
     */
    ~ReportManager();
    
    // 禁用拷贝（防止多个实例同时操作同一文件）
    ReportManager(const ReportManager&) = delete;
    ReportManager& operator=(const ReportManager&) = delete;
    
    // 允许移动（支持智能指针管理）
    ReportManager(ReportManager&&) = default;
    ReportManager& operator=(ReportManager&&) = default;
    
    /**
     * @brief 注册 UI 回调函数
     * @param callback 符合 UiCallback 签名的可调用对象
     * 
     * 典型用法：
     * report_manager.setUiCallback([](const ReportData& d) {
     *     ui.updateTrackPosition(d.track_id, d.x, d.y, d.z);
     * });
     */
    void setUiCallback(UiCallback callback);
    
    /**
     * @brief 接收并处理一条上报数据（核心入口）
     * @param data 待处理的上报数据
     * 
     * 执行流程：
     * 1. 将 data 追加写入 CSV 文件（若文件打开成功）
     * 2. 调用已注册的 UI 回调（若有）
     */
    void receiveReport(const ReportData& data);
    
    /**
     * @brief 检查 CSV 文件是否正常打开
     * @return true 文件可用；false 文件打开失败或已关闭
     */
    bool isFileOpen() const;
    
    /**
     * @brief 获取当前已处理的报告总数（统计/调试用）
     */
    size_t getTotalReportsProcessed() const;
    
    /**
     * @brief 重置ReportManager状态（空函数，保持接口一致性）
     */
    void reset();

private:
    std::ofstream csv_file;           // CSV 文件输出流
    UiCallback ui_callback;            // UI 回调（可为空）
    size_t total_reports_processed;    // 处理计数器
    
    /**
     * @brief 内部方法：将单条数据写入 CSV
     */
    void writeCSV(const ReportData& data);
    
    /**
     * @brief 内部方法：写入 CSV 表头（仅在新文件时调用）
     */
    void writeCSVHeader();
};
```

### 3.2 构造函数实现

```cpp
ReportManager::ReportManager(const std::string& csv_file_path)
    : total_reports_processed(0)
{
    // 自动创建父目录（若不存在）
    std::filesystem::path path(csv_file_path);
    if (path.has_parent_path() && !std::filesystem::exists(path.parent_path())) {
        try {
            std::filesystem::create_directories(path.parent_path());
        } catch (const std::exception& e) {
            std::cerr << "[ReportManager] Failed to create directory: "
                      << path.parent_path() << " - " << e.what() << std::endl;
        }
    }

    // 以追加模式打开（不会覆盖已有内容）
    csv_file.open(csv_file_path, std::ios::app);

    if (!csv_file.is_open()) {
        std::cerr << "[ReportManager] Warning: Cannot open CSV file: "
                  << csv_file_path << std::endl;
        return;
    }

    // 判断是否需要写入表头
    // 通过文件系统检查文件大小，若为空或不存�在则写入表头
    bool need_header = false;
    try {
        if (std::filesystem::exists(csv_file_path)) {
            need_header = (std::filesystem::file_size(csv_file_path) == 0);
        } else {
            need_header = true;  // 文件不存在，需要写入表头
        }
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error checking file size: " << e.what() << std::endl;
        need_header = true;  // 出错时默认写入表头
    }
    
    if (need_header) {
        writeCSVHeader();
    }
}
```

**目录自动创建特性**:
- ✅ 支持嵌套路径自动创建（如 `output/subdir/tracks.csv`）
- ✅ 使用 `std::filesystem::create_directories` 确保多级目录一次性创建
- ✅ 创建失败时记录错误日志，但不影响后续流程（优雅降级）

### 3.3 核心方法：receiveReport

```cpp
void ReportManager::receiveReport(const ReportData& data) {
    // 第一步：持久化到 CSV（容错）
    bool csv_write_success = false;
    try {
        writeCSV(data);
        csv_write_success = true;
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error writing to CSV: " << e.what() << std::endl;
        // 不向上抛出，不影响 UI 回调和主流程
    }

    // 第二步：转发给 UI（若有注册回调，容错）
    try {
        if (ui_callback) {
            ui_callback(data);
        }
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error in UI callback: " << e.what() << std::endl;
        // 不向上抛出，确保主流程能继续工作
    }

    // 第三步：更新统计计数器（仅CSV写入成功时计数）
    if (csv_write_success) {
        total_reports_processed++;
    }
}
```

**执行顺序的重要性**:
1. **先写文件再回调**: 确保 UI 展示前数据已安全落盘
2. **同步回调**: 避免异步队列导致的延迟或乱序
3. **仅CSV成功时计数**: 如果写入失败，不影响统计准确性
4. **try-catch 容错**: CSV 写入和 UI 回调的异常不会互相影响，也不会中断主流程

### 3.4 内部方法实现

#### 3.4.1 CSV 数据行写入

```cpp
void ReportManager::writeCSV(const ReportData& data) {
    // 安全检查
    if (!csv_file.is_open()) return;
    
    // 格式：TrackID,FrameIndex,Timestamp_ms,X,Y,Z
    csv_file << data.track_id         << ","
             << data.frame_index      << ","
             << data.timestamp_ms     << ","
             << data.x                << ","
             << data.y                << ","
             << data.z                << "\n";  // 使用 \n 保证跨平台兼容性
    
    // 立即刷新缓冲区（确保每条记录即时落盘，防断电丢失）
    csv_file.flush();
}
```

**为什么使用 `\n` 而不是 `std::endl`?**
- `std::endl` = 写入换行符 + 强制 flush（每次都 flush 性能较差）
- 本方法显式调用 `flush()` 已保证数据安全，无需依赖 endl

#### 3.4.2 CSV 表头写入

```cpp
void ReportManager::writeCSVHeader() {
    if (!csv_file.is_open()) return;
    
    csv_file << "TrackID"
             << ",FrameIndex"
             << ",Timestamp_ms"
             << ",X"
             << ",Y"
             << ",Z"
             << "\n";
    
    csv_file.flush();
}
```

### 3.5 析构函数

```cpp
ReportManager::~ReportManager() {
    if (csv_file.is_open()) {
        csv_file.flush();  // 确保最后一批数据写入
        csv_file.close();  // 显式关闭（虽然 ofstream 析构时会自动关闭）
        
        std::cout << "[ReportManager] Closed CSV file. Total reports processed: "
                  << total_reports_processed << std::endl;
    }
}
```

### 3.6 辅助方法

#### 3.6.1 生成带日期的文件名

```cpp
std::string ReportManager::generateDatedFilename(const std::string& base_name) {
    // 获取当前日期
    std::time_t now = std::time(nullptr);
    std::tm* local_time = std::localtime(&now);
    
    // 格式化日期为 YYYY-MM-DD
    std::ostringstream date_stream;
    date_stream << std::put_time(local_time, "%Y-%m-%d");
    std::string date_str = date_stream.str();
    
    // 查找文件扩展名
    std::filesystem::path path(base_name);
    std::string stem = path.stem().string();
    std::string extension = path.extension().string();
    
    // 生成带日期的文件名
    return date_str + "_" + stem + extension;
}
```

**使用示例**:
```cpp
auto filename = ReportManager::generateDatedFilename("tracks.csv");
// 返回如 "2026-06-04_tracks.csv"
auto mgr = std::make_shared<ReportManager>("output/" + filename);
```

#### 3.6.2 重置方法

```cpp
void ReportManager::reset() {
    // 空函数，保持接口一致性
}
```

> 当前 `reset()` 为空实现。未来若需要清空 CSV 文件或重置统计计数器，可在此处扩展。

---

## 4. CSV 文件格式规范

### 4.1 文件规格概览

| 属性 | 规范 |
|------|------|
| **编码** | UTF-8（无 BOM） |
| **分隔符** | 英文逗号 `,` |
| **行结束符** | `\n` (Unix 风格，兼容 Windows/Mac) |
| **小数点** | 英文句号 `.`（标准 C++ double 输出格式） |
| **扩展名** | `.csv`（可直接用 Excel、LibreOffice Calc、Python pandas 打开） |

### 4.2 表头定义

```
TrackID,FrameIndex,Timestamp_ms,X,Y,Z
```

| 列名 | 数据类型 | 示例值 | 说明 |
|------|---------|--------|------|
| `TrackID` | 无符号整数 (`uint32_t`) | `3847291021` | 航迹的唯一 ID |
| `FrameIndex` | 整数 (`int`) | `15` | 该航迹的第几个上报点（从 1 开始） |
| `Timestamp_ms` | 长整数 (`long long`) | `1685577600000` | 毫秒级时间戳 |
| `X` | 浮点数 (`double`) | `12.3456789` | X 坐标（米） |
| `Y` | 浮点数 (`double`) | `-67.8901234` | Y 坐标（米，可为负值表示方向） |
| `Z` | 浮点数 (`double`) | `1.56` | Z 坐标/高度（米） |

### 4.3 数据行示例

```csv
TrackID,FrameIndex,Timestamp_ms,X,Y,Z
3847291021,1,1685577600000,10.5,20.3,1.5
3847291021,2,1685577600500,11.2,21.1,1.52
3847291021,3,1685577601000,12.0,22.0,1.48
2093847561,1,1685577600500,-5.3,15.7,0.9
2093847561,2,1685577601000,-4.8,16.2,0.92
3847291021,4,1685577601500,12.8,22.9,1.51
```

### 4.4 数据特征说明

#### 4.4.1 多航迹交织

- 不同 `track_id` 的数据行按**接收时间顺序**交错出现（反映实际处理时序）
- 同一航迹的数据行不一定连续（中间可能穿插其他航迹的报告）

#### 4.4.2 FrameIndex 连续性

- 单个 `track_id` 内部的 `frame_index` 是**严格单调递增**的（1, 2, 3, ...）
- 若出现跳号（例如从 5 直接跳到 7），说明中间某帧未产生报告（可能是 COAST 状态）

#### 4.4.3 时间戳规律

- 同一时间戳可能对应多行（多目标同时被上报）
- 时间戳间隔通常等于 `DT`（默认 0.5 秒 = 500 ms），但不绝对精确

### 4.5 CSV 使用建议（给下游用户）

#### Python (pandas) 读取示例:

```python
import pandas as pd

df = pd.read_csv('tracks.csv')

# 按航迹分组查看
for track_id, group in df.groupby('TrackID'):
    print(f"Track {track_id}: {len(group)} points, duration {group['Timestamp_ms'].iloc[-1] - group['Timestamp_ms'].iloc[0]} ms")
    
    # 绘制 XY 平面轨迹
    import matplotlib.pyplot as plt
    plt.plot(group['X'], group['Y'], marker='o', label=f'Track {track_id}')

plt.legend()
plt.xlabel('X (m)')
plt.ylabel('Y (m)')
plt.title('Trajectory Visualization')
plt.show()
```

#### Excel 打开注意事项:
- 双击 `.csv` 文件即可打开
- 如果 X/Y/Z 列未正确识别为数字，请检查系统区域设置中的小数点符号
- 建议使用"数据→分列"功能确保正确解析

---

## 5. UI 回调对接协议

### 5.1 回调机制设计

ReportManager 采用**观察者模式 (Observer Pattern)** 的简化版本：

```
TrackManager                    ReportManager                     UI Layer
    │                               │                                │
    │ receiveReport(data)           │                                │
    │──────────────────────────────▶│                                │
    │                               │ writeCSV(data)                 │
    │                               │──────────▶ (磁盘)              │
    │                               │                                │
    │                               │ ui_callback(data)              │
    │                               │──────────────────────────────▶│
    │                               │                         updateDisplay()
```

### 5.2 回调注册接口

```cpp
// 设置回调（通常在初始化阶段完成一次）
report_manager->setUiCallback([](const ReportData& data) {
    // TODO: 实现 UI 更新逻辑
});
```

### 5.3 UI 回调的实现要求

#### 5.3.1 函数签名约束

```cpp
// 回调必须满足此签名（或可隐式转换为此类型）
void myCallback(const ReportData& data);

// 或使用 lambda（捕获上下文）
auto callback = [this](const ReportData& data) {
    this->ui_handler->onNewTrackPoint(data);
};

// 或使用 std::bind 绑定成员函数
auto bound_callback = std::bind(&MyUIHandler::handleReport, ui_handler, std::placeholders::_1);
```

#### 5.3.2 回调内的允许操作

✅ **推荐操作**:
- 更新内存中的数据结构（如轨迹点列表）
- 发送信号/事件给 UI 渲染线程（Qt 的 signal/slot）
- 将数据插入线程安全的队列供消费

❌ **禁止操作**:
- 执行耗时计算（阻塞主流程）
- 执行 I/O 操作（除必要的 UI 刷新外）
- 抛出未被捕获的异常（会导致程序崩溃）

#### 5.3.3 线程安全性假设

**当前模型**: 单线程环境，回调在 `TrackManager::processFrame()` 的调用栈内同步执行。

**如果未来引入多线程**:
- 需要确保回调内部的 UI 操作是线程安全的
- 建议通过信号槽机制或消息队列解耦
- 或者使用互斥锁保护共享数据结构

### 5.4 实际对接示例（伪代码）

#### 场景 A: Qt GUI 应用

```cpp
// 在 MainWindow 初始化代码中
auto* report_mgr = new ReportManager("output/tracks.csv");

// 注册 Qt 信号槽风格的回调
report_mgr->setUiCallback([this](const ReportData& data) {
    // 通过 Qt::QueuedConnection 在主线程安全更新 UI
    QMetaObject::invokeMethod(this, [this, data]() {
        this->addTrackPointToScene(
            static_cast<int>(data.track_id),
            QPointF(data.x, data.y),
            data.z,
            data.timestamp_ms
        );
    }, Qt::QueuedConnection);
});
```

#### 场景 B: Python 绑定（pybind11）

```cpp
// C++ 侧导出接口
PYBIND11_MODULE(report_binding, m) {
    py::class_<ReportManager>(m, "ReportManager")
        .def(py::init<const std::string&>())
        .def("set_ui_callback", [](ReportManager& self, py::function cb) {
            self.setUiCallback([cb](const ReportData& data) {
                // 将 C++ 结构体转换为 Python dict
                py::dict result;
                result["track_id"] = data.track_id;
                result["frame_index"] = data.frame_index;
                result["timestamp_ms"] = data.timestamp_ms;
                result["x"] = data.x;
                result["y"] = data.y;
                result["z"] = data.z;
                
                cb(result);  // 调用 Python 回调
            });
        })
        .def("receive_report", &ReportManager::receiveReport);
}

# Python 侧使用
import report_binding as rpt

manager = rpt.ReportManager("output/tracks.csv")

def on_new_report(data):
    print(f"Track {data['track_id']} at ({data['x']:.2f}, {data['y']:.2f})")

manager.set_ui_callback(on_new_report)
```

---

## 6. 与 TrackManager 的集成方式

### 6.1 组装关系图

```
main.cpp (或应用程序入口)
    │
    ├── 创建 ReportManager (CSV + UI回调)
    ├── 创建 TrackManager (持有 ReportManager 的 shared_ptr)
    │
    ├── 主循环:
    │   ├── 从 Cluster 模块获取 vector<Point3D>
    │   ├── track_manager->processFrame(detections, timestamp)
    │   │   └── (内部) collectReports() → report_manager->receiveReport()
    │   └── 重复...
    │
    └── 结束时: TrackManager 析构 → ReportManager 析构 (关闭 CSV)
```

### 6.2 初始化代码模板

```cpp
#include "TrackManager.h"
#include "ReportManager.h"

int main() {
    // 第一步：创建 ReportManager（先于 TrackManager）
    auto report_mgr = std::make_shared<ReportManager>("output/trajectory_data.csv");
    
    // 第二步：（可选）注册 UI 回调
    report_mgr->setUiCallback(/* 你的回调函数 */);
    
    // 第三步：创建 TrackManager 并注入依赖
    TrackManager track_manager(report_mgr);
    
    // 第四步：主处理循环
    while (/* 有更多帧 */) {
        // 从 Cluster 模块获取当前帧的检测结果
        std::vector<Point3D> detections = cluster_module.processNextFrame();
        long long timestamp = getCurrentTimestampMs();
        
        // 处理一帧（内部触发上报）
        track_manager.processFrame(detections, timestamp);
    }
    
    return 0;
}  // 析构顺序：track_manager → report_manager (CSV 关闭)
```

### 6.3 依赖注入的优势

| 传统硬编码方式 | 当前依赖注入方式 |
|---------------|-----------------|
| TrackManager 内部 new ReportManager | 外部创建后通过构造函数传入 |
| 无法替换单元测试中无法写入文件 | 测试时可注入 MockReportManager |
| 无法禁用上报功能 | 传 nullptr 即可跳过上报（需添加 nullptr 检查） |
| 耦合度高，难以复用 | 松耦合，各组件可独立演化 |

### 6.4 禁用上报的场景处理

如果某些运行模式下不需要 CSV 和 UI 上报：

```cpp
// 场景：纯后台批处理（无 UI，不需保存 CSV）
TrackManager track_manager(nullptr);  // 不传 ReportManager

// TrackManager 内部需增加防护：
void TrackManager::collectReports(long long timestamp_ms) {
    if (!report_manager) return;  // ← 这行是关键
    // ... 正常收集逻辑 ...
}
```

---

## 7. 异常处理与健壮性保障

### 7.1 可能出现的异常情况

| 异常场景 | 触发条件 | 影响范围 | 处理策略 |
|---------|---------|---------|---------|
| **父目录创建失败** | 路径无效、权限不足、磁盘满 | 仅影响 CSV 写入 | 构造函数警告+运行时静默跳过 |
| **CSV 文件打开失败** | 路径无效、权限不足、磁盘满 | 所有后续写入操作失效 | 构造函数警告+运行时静默跳过 |
| **CSV 写入中途错误** | 磁盘空间耗尽、文件被外部删除 | 当前行丢失，后续可能也失败 | catch 异常继续执行（不中断主流程） |
| **UI 回调抛出异常** | 回调实现有 bug | 程序崩溃（未捕获） | 在 receiveReport 中 try-catch 包裹 |
| **并发写入冲突** | 多线程同时调用 receiveReport | 数据错乱或截断 | 当前设计为单线程，未来需加锁 |
| **文件路径含非法字符** | Windows 下路径含 `< > : " \| ? *` | 构造函数失败 | 提前验证或依赖 OS 错误反馈 |

### 7.2 异常处理的实现细节

#### 7.2.1 receiveReport 的防御性包装

```cpp
void ReportManager::receiveReport(const ReportData& data) {
    // --- CSV 写入（容错）---
    bool csv_write_success = false;
    try {
        writeCSV(data);
        csv_write_success = true;
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error writing to CSV: " << e.what() << std::endl;
        // 不向上抛出，不影响 UI 回调和主流程
    }
    
    // --- UI 回调（容错）---
    try {
        if (ui_callback) {
            ui_callback(data);
        }
    } catch (const std::exception& e) {
        std::cerr << "[ReportManager] Error in UI callback: " << e.what() << std::endl;
        // 不向上抛出，确保 TrackManager 能继续工作
    }
    
    // --- 统计更新（仅CSV写入成功时计数）---
    if (csv_write_success) {
        total_reports_processed++;
    }
}
```

**为什么选择 catch 而不是让异常传播?**
- ✅ ReportManager 是**辅助输出模块**，其故障不应导致核心跟踪逻辑停止
- ✅ 符合"优雅降级 (Graceful Degradation)"的设计哲学
- ⚠️ 但需要在日志系统中明确记录，以便运维人员发现

#### 7.2.2 文件系统的防御性编程

构造函数已实现父目录自动创建功能，无需额外防护：

```cpp
// 构造函数（已实现目录自动创建）
ReportManager::ReportManager(const std::string& csv_file_path)
    : total_reports_processed(0)
{
    std::filesystem::path path(csv_file_path);
    if (path.has_parent_path() && !std::filesystem::exists(path.parent_path())) {
        try {
            std::filesystem::create_directories(path.parent_path());
        } catch (const std::exception& e) {
            std::cerr << "[ReportManager] Failed to create directory: "
                      << path.parent_path() << " - " << e.what() << std::endl;
        }
    }

    csv_file.open(csv_file_path, std::ios::app);
    // ... 其余逻辑
}
```

### 7.3 日志与监控

#### 7.3.1 建议的关键日志点

| 日志级别 | 触发时机 | 信息内容 |
|---------|---------|---------|
| INFO | 构造函数成功 | `[ReportManager] CSV file opened: {path}` |
| WARNING | 构造函数失败 | `[ReportManager] Cannot open CSV file: {path}` |
| WARNING | writeCSV 时文件不可用 | `[ReportManager] CSV not available, skipping write for track {id}` |
| ERROR | UI 回调异常 | `[ReportManager] UI callback exception: {what()} |
| INFO | 析构时 | `[ReportManager] Closed. Total reports: {count}` |

#### 7.3.2 运行时指标暴露

```cpp
struct ReportManagerMetrics {
    size_t total_reports;           // 总处理数量
    size_t successful_csv_writes;   // 成功写入 CSV 的次数（需额外计数器）
    size_t failed_csv_writes;       // 失败次数
    size_t successful_callbacks;    // 成功回调次数
    size_t failed_callbacks;        // 回调失败次数
    double avg_write_time_ms;       // 平均写入耗时（性能优化参考）
};

ReportManagerMetrics getMetrics() const;  // 监控/诊断接口
```

---

## 8. 文件结构与版本信息

### 8.1 当前目录结构

```
TrackRpt/
├── trackRpt.md              # 本文档（算法规格说明书）
├── ReportManager.h           # ReportManager 类声明
├── ReportManager.cpp         # ReportManager 类实现
└── CMakeLists.txt            # 构建配置
```

### 8.2 依赖关系

```
TrackLifeMng/TrackManager.h  ──include──▶  TrackRpt/ReportManager.h
TrackRpt/ReportManager.h     ──include──▶  DetectConfig.h
```

---

## 附录 A: ReportData 字段的 UI 映射参考

如果下游 UI 使用 PyQt（参考现有项目 `UI/core/interfaces.py` 的 `TrackedObject`），映射关系如下：

| ReportData 字段 | TrackedObject 字段 | 备注 |
|----------------|---------------------|------|
| `track_id` | `uid` (str) | 需要转换为字符串：`std::to_string(data.track_id)` |
| `frame_index` | — (新增字段) | 当前 TrackedObject 无对应属性，可扩展 |
| `timestamp_ms` | `timestamp` (float) | 类型转换：毫秒→秒 `/ 1000.0` |
| `x, y, z` | `center` (QVector3D) | 直接映射：`QVector3D(data.x, data.y, data.z)` |

**扩展建议**: 在 `TrackedObject` 中新增 `frame_index` 字段以完整接收 ReportData。

## 附录 B: 性能优化建议（可选）

### B.1 CSV 写入性能

**当前方案**: 每次 `receiveReport` 都调用 `flush()`（即时落盘）

**潜在瓶颈**: 高频写入时频繁 flush 影响 I/O 吞吐量

**优化方案**（适用于高吞吐场景）:

```cpp
// 方案：批量缓冲（每 N 条或每 T 毫秒 flush 一次）
static constexpr size_t FLUSH_INTERVAL = 10;  // 每 10 条 flush 一次

void ReportManager::writeCSV(const ReportData& data) {
    if (!csv_file.is_open()) return;
    
    csv_file << /* ... */;
    
    if (++write_count_since_last_flush >= FLUSH_INTERVAL) {
        csv_file.flush();
        write_count_since_last_flush = 0;
    }
}

// 析构时强制 flush 剩余数据
ReportManager::~ReportManager() {
    if (csv_file.is_open()) {
        csv_file.flush();  // 确保最后的缓冲数据写入
        csv_file.close();
    }
}
```

**权衡**: 牺牲一定的实时性换取更高的吞吐量。对于典型的雷达跟踪场景（每 0.5 秒一帧），当前的每次 flush 方案已经足够。

### B.2 内存分配优化

- **ReportData 传递方式**: 当前按值传递（结构体较小，约 40 字节），拷贝开销可忽略。若未来字段增多，考虑改为 const 引用。
- **字符串操作**: CSV 写入中无动态字符串拼接，性能友好。

## 附录 C: 测试用例建议

### C.1 单元测试覆盖要点

| 测试场景 | 验证目标 | 预期结果 |
|---------|---------|---------|
| 构造新文件 | 自动生成表头 | CSV 第一行 = `"TrackID,FrameIndex,...\n"` |
| 构造已有文件 | 不重复写表头 | 文件原有内容不变，新数据追加 |
| receiveReport 正常流程 | CSV 写入 + 回调触发 | 文件多一行，回调被调用一次 |
| receiveReport 无回调 | 仅写入 CSV | 文件正常，无 crash |
| receiveReport 回调异常 | 异常不传播 | 主流程继续，错误日志记录 |
| 文件打开失败 | 优雅降级 | 对象可用但 write 操作全部跳过 |
| 大数据量压力测试 | 内存泄漏检测 | 处理 100 万条后无内存增长 |
| 并发安全性（未来） | 无数据竞争 | 多线程调用后数据完整性保持 |

### C.2 集成测试场景

```
测试脚本概念:
1. 启动 TrackManager + ReportManager（连接 mock UI 回调）
2. 模拟输入 100 帧 Cluster 检测数据
3. 验证:
   a) CSV 文件行数 = 上报的 ReportData 总数
   b) CSV 内容可通过 pandas 正确解析
   c) mock UI 回调被调用的次数 = CSV 行数
   d) 每条回调数据与 CSV 对应行完全一致
4. 清理临时文件
```

---

> **文档维护信息**
> - **创建日期**: 2026-05-31
> - **最后更新**: 2026-06-04
> - **作者**: Algorithm Design Team
> - **审核状态**: 已实现，文档与代码同步
> - **更新内容**: v2.0 — 补充 generateDatedFilename/reset 方法；修正构造函数表头判断逻辑（file_size 替代 tellp）；修正 receiveReport 实际实现（try-catch 容错+条件计数）；更新模块目录结构（已迁至 TrackRpt/）；移除过时的迁移指南
