# DetectNode 点云检测跟踪系统 - 主架构文档

> **文档版本**: v2.2
> **更新日期**: 2026-06-04
> **状态**: 有效
> **关联文档**: [Cluster.md](../Cluster/Cluster.md) | [trackLifeMng.md](../TrackLifeMng/trackLifeMng.md) | [trackRpt.md](../TrackRpt/trackRpt.md) | [ui.md](../UI/ui.md)

---

## 1. 产品概述

### 1.1 核心定位

点云检测跟踪系统：输入仿真多帧PCD点云数据，经聚类和航迹管理处理后，输出带唯一UID的航迹轨迹，供UI右窗口按不同颜色绘制轨迹。

### 1.2 系统空间定义

- **空间范围**: 空域1000米的正向三维空间
- **探测器位置**: 原点 (0, 0, 0)
- **坐标系**: X-前, Y-左, Z-上

### 1.3 核心流程

```
PCD文件帧序列 → Open3D读取 → 原始点云(N,3)
    → Cluster模块(DBSCAN) → 簇中心centroids(M,3)
    → TrackLifeMng模块 → 航迹状态更新
    → TrackRpt模块(ReportManager) → CSV保存 + UI回调
    → UI右窗口(按UID颜色绘制轨迹)
```

---

## 2. 模块职责

| 模块 | 职责 | 语言 | 状态 |
|------|------|------|------|
| **PointProcess** | PCD仿真数据生成（独立工具，不参与主流程） | Python | ✅ 已完成 |
| **Cluster** | DBSCAN聚类，输入点云输出簇中心 | C++ | ✅ 已完成 |
| **TrackLifeMng** | 航迹生命周期管理、数据关联、状态机 | C++ | ✅ 已完成 |
| **TrackRpt** | 航迹数据上报、CSV持久化、UI回调 | C++ | ✅ 已完成 |
| **Main** | 主流程编排、C++模块绑定、算法集成 | Python/C++ | ✅ 已完成 |
| **UI** | PyQt5界面、点云渲染、轨迹可视化 | Python | ⚠️ 部分完成 |

---

## 3. 数据流详解

### 3.1 完整数据流

```
┌─────────────────┐     frame_XXXX.pcd      ┌──────────────────┐
│   PointProcess   │ ─────────────────────▶ │   Open3D (UI)     │
│  (独立仿真工具)   │    PCD文件序列          │   读取点云        │
└─────────────────┘                         └────────┬─────────┘
                                                      │ numpy (N,3)
                                                      ▼
                                             ┌──────────────────┐
                                             │  WorkerThread     │
                                             │  (UI工作线程)      │
                                             └────────┬─────────┘
                                                      │ process_frame()
                                                      ▼
                                             ┌──────────────────┐
                                             │  TrackingCore     │
                                             │  (算法抽象接口)    │
                                             └────────┬─────────┘
                                                      │
                                    ┌─────────────────┼─────────────────┐
                                    │                 │                 │
                                    ▼                 ▼                 ▼
                           ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
                           │ Dummy算法     │  │ Real算法      │  │ 其他算法      │
                           │ (已实现)      │  │ (已实现)      │  │ (可扩展)      │
                           └──────────────┘  └──────────────┘  └──────────────┘
                                                      │
                                    ┌─────────────────┴─────────────────┐
                                    │                                   │
                                    ▼                                   ▼
                           ┌──────────────┐                   ┌──────────────┐
                           │ cluster_binding │                 │ track_binding │
                           │   (C++扩展)    │                   │  (C++扩展)     │
                           └───────┬───────┘                   └───────┬───────┘
                                   │                                     │
                                   ▼                                     ▼
                          ┌─────────────────┐               ┌─────────────────────┐
                          │   DBSCAN.run    │               │   TrackManager      │
                          │   full()        │               │   .processFrame()   │
                          └────────┬────────┘               └──────────┬──────────┘
                                   │                                  │
                                   │ centroids                        │ ReportData[]
                                   ▼                                  ▼
                          ┌─────────────────┐               ┌─────────────────────┐
                          │  TrackManager   │ ───────────▶  │   ReportManager     │
                          │  (C++核心)      │               │   (CSV + UI回调)    │
                          └─────────────────┘               └─────────────────────┘
```

### 3.2 各模块数据规格

| 模块 | 输入 | 输出 |
|------|------|------|
| **Open3D** | PCD文件 | numpy.ndarray (N, 3) |
| **Cluster** | numpy.ndarray (N, 3) | centroids (M, 3), labels (N,) |
| **TrackLifeMng** | vector\<Point3D\> (M个检测点) | 航迹状态更新 |
| **TrackRpt** | ReportData | CSV文件 + UI回调 |
| **UI** | TrackedObject列表 | 3D轨迹渲染 |

---

## 4. 架构设计

### 4.1 分层架构

```
┌────────────────────────────────────────────────────────────────┐
│                         UI 层 (PyQt5)                           │
│   MainWindow → WorkerThread → TrackingCoreInterface             │
│                          ↓ process_frame()                      │
│              RealTrackingCore (implements TrackingCoreInterface)│
└─────────────────────────────┬──────────────────────────────────┘
                              │
┌─────────────────────────────▼──────────────────────────────────┐
│                    Main/MainProcess (Python)                    │
│                     DetectMainProcess 类                         │
│   1. initialize(): 创建 DBSCAN + TrackManager + ReportManager  │
│   2. process_frame(): 完整链路处理                              │
│   3. reset(): 重建 TrackManager                                 │
│   4. shutdown(): 释放资源                                       │
└─────────────────────────────┬──────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              │                               │
┌─────────────▼─────────────┐   ┌───────────▼─────────────────┐
│     cluster_binding        │   │       track_binding         │
│       (C++ pybind11)        │   │        (C++ pybind11)       │
│   • DBSCAN.run_full()      │   │   • TrackManager            │
│                             │   │   • ReportManager           │
└─────────────┬───────────────┘   └───────────┬─────────────────┘
              │                               │
              ▼                               ▼
     ┌─────────────────┐            ┌─────────────────────┐
     │  Cluster (C++)  │            │   TrackLifeMng      │
     │     DBSCAN      │            │     (C++)           │
     └─────────────────┘            │   • TrackManager    │
                                    │   • Track           │
                                    │   • IdManager       │
                                    └──────────┬──────────┘
                                               │
                                    ┌──────────▼──────────┐
                                    │     TrackRpt (C++)  │
                                    │   ReportManager     │
                                    └─────────────────────┘
```

### 4.2 UI回调流程

```
TrackManager.processFrame()
        │
        ▼
collectReports(timestamp_ms)
        │
        ▼
ReportManager.receiveReport(ReportData)
        │
        ├──────────────────┐
        ▼                  ▼
  CSV文件写入        py::function回调
                              │
                              ▼
                    Python UiCallback
                              │
                              ▼
                    TrackedObject列表
                              │
                              ▼
                    UI右窗口按UID着色渲染
```

---

## 5. 当前实现状态

### 5.1 已完成模块

| 模块 | 文件 | 说明 |
|------|------|------|
| ✅ Cluster | `Cluster/DBSCAN.cpp`, `Cluster.h` | DBSCAN聚类算法 |
| ✅ Cluster绑定 | `Cluster/bindings/dbscan_binding.cpp` | pybind11扩展 |
| ✅ TrackLifeMng | `TrackLifeMng/TrackManager.cpp` | 航迹管理核心 |
| ✅ TrackLifeMng绑定 | `TrackLifeMng/bindings/track_binding.cpp` | pybind11扩展 |
| ✅ TrackRpt | `TrackRpt/ReportManager.cpp` | 上报与CSV |
| ✅ Main流程 | `Main/mainprocess.py` | DetectMainProcess类 |
| ✅ UI接口 | `UI/core/interfaces.py` | TrackingCoreInterface |
| ✅ Dummy算法 | `UI/core/interfaces.py` | DummyTrackingCore |
| ✅ 测试脚本 | `test_main_pipeline.py` | 完整链路验证 |

### 5.2 待完成模块

| 优先级 | 任务 | 关联文件 | 依赖 |
|--------|------|----------|------|
| **P0** | 创建RealTrackingCore | `UI/core/algorithms/real_tracking_core.py` | DetectMainProcess |
| **P1** | 集成real算法到UI | `UI/main.py`, `UI/ui/main_window.py` | RealTrackingCore |

### 5.3 PointProcess说明

`PointProcess/` 是独立运行的PCD仿真数据生成工具，**不参与主流程**。

```
PointProcess/
├── 三圆周运动/output/     # 200帧PCD + generate.py
├── 三方向直线飞行/output/ # 48帧PCD + generate.py
└── 单目标直线飞行/        # (如存在)
```

**用途**: 作为UI的输入数据源，用户通过UI选择这些目录来加载仿真点云。

---

## 6. 接口定义

### 6.1 TrackingCoreInterface (UI层)

```python
class TrackingCoreInterface(ABC):
    @abstractmethod
    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool: ...

    @abstractmethod
    def process_frame(self, frame_points: np.ndarray, timestamp: float) -> TrackingResult: ...

    @abstractmethod
    def reset(self) -> None: ...

    @abstractmethod
    def get_state(self) -> AlgorithmState: ...

    @abstractmethod
    def shutdown(self) -> None: ...
```

### 6.2 TrackedObject (UI层)

```python
@dataclass
class TrackedObject:
    uid: int                    # 航迹唯一ID
    points: np.ndarray          # 簇内点云 (M, 3)
    center: tuple               # 中心点 (x, y, z)
    velocity: Optional[tuple]   # 速度向量
    metadata: Dict[str, Any]    # 扩展数据
```

### 6.3 ReportData (C++层)

```cpp
struct ReportData {
    uint32_t track_id;        // 航迹唯一ID
    int frame_index;          // 该航迹的第N个上报点
    long long timestamp_ms;   // 时间戳
    double x, y, z;          // 位置坐标
};
```

### 6.4 DetectMainProcess API (Main层)

```python
class DetectMainProcess:
    def __init__(self, eps=2.0, min_pts=5, csv_output_dir="trackRptResult", ui_callback=None):
        """初始化检测主流程（不创建组件，仅保存参数）"""

    def initialize(self) -> bool:
        """创建 DBSCAN + ReportManager + TrackManager，返回是否成功"""

    def process_frame(self, frame_points: np.ndarray, timestamp: float) -> Dict:
        """处理单帧点云，返回:
        {
            'success': bool,
            'centroids': np.ndarray,       # (M, 3) 簇中心
            'labels': np.ndarray,          # (N,) 逐点簇标签
            'report_data': List[Dict],     # UI回调收集的上报数据
            'active_tracks': int,           # 活跃航迹数量
            'processing_time': float,       # 处理耗时（毫秒）
            'frame_count': int              # 已处理帧数
        }
        失败时返回: {'success': False, 'error': str, 'centroids': np.array([]), 'report_data': []}
        """

    def reset(self) -> None:
        """重置 TrackManager 和 ReportManager 状态，清空帧计数和上报缓存"""

    def shutdown(self) -> None:
        """释放所有组件（TrackManager, ReportManager, DBSCAN）"""

    @property
    def is_initialized(self) -> bool:
        """是否已初始化"""

    @property
    def frame_count(self) -> int:
        """已处理的帧数"""

    def get_report_data_buffer(self) -> List[Dict]:
        """获取当前缓存的上报数据（副本）"""
```

---

## 7. 实施指南

### 7.1 已完成任务

| 步骤 | 任务 | 状态 |
|------|------|------|
| 第一步 | 创建 `TrackLifeMng/bindings/track_binding.cpp` | ✅ 已完成 |
| 第二步 | 取消 `TrackManager.cpp:251` 注释 | ✅ 已完成 |
| 第三步 | 创建 `Main/mainprocess.py` | ✅ 已完成 |
| 第四步 | 创建 `UI/core/algorithms/real_tracking_core.py` | ⏳ 待完成 |
| 第五步 | 集成real算法到UI | ⏳ 待完成 |

### 7.2 核心实现示例

#### track_binding.cpp 关键绑定

```cpp
// ReportManager 绑定
py::class_<ReportManager, std::shared_ptr<ReportManager>>(m, "ReportManager")
    .def(py::init<const std::string&>())
    .def("set_ui_callback", [](ReportManager& self, py::function callback) {
        self.setUiCallback([callback](const ReportData& data) {
            py::gil_scoped_acquire acquire;
            py::dict result;
            result["track_id"] = data.track_id;
            result["x"] = data.x; result["y"] = data.y; result["z"] = data.z;
            callback(result);
        });
    });

// TrackManager 绑定
py::class_<TrackManager>(m, "TrackManager")
    .def(py::init<std::shared_ptr<ReportManager>, double>())
    .def("process_frame", [](TrackManager& self, 
                             py::array_t<double> detections,
                             long long timestamp_ms) {
        std::vector<Point3D> points = ndarray_to_points(detections);
        self.processFrame(points, timestamp_ms);
    });
```

#### DetectMainProcess 核心流程

```python
# initialize() 内部流程:
# 1. 创建 DBSCAN:    cluster_binding.DBSCAN(eps, min_pts)
# 2. 创建输出目录:    os.makedirs(csv_output_dir, exist_ok=True)
# 3. 创建 ReportManager: track_binding.ReportManager(csv_path)
# 4. 注册UI回调:      report_manager.set_ui_callback(callback_wrapper)
# 5. 创建 TrackManager: track_binding.TrackManager(report_mgr=report_manager)

def process_frame(self, frame_points, timestamp):
    # Step 1: DBSCAN聚类
    labels, centroids = self._dbscan.run_full(frame_points)

    # Step 2: TrackManager处理（如果有检测结果）
    if len(centroids) > 0:
        self._track_manager.process_frame(centroids, int(timestamp * 1000))

    # Step 3: 返回结果（报告数据通过回调收集）
    return {
        'success': True,
        'centroids': centroids,
        'labels': labels,
        'report_data': list(self._report_data_buffer),
        'active_tracks': self._track_manager.get_active_track_count(),
        'processing_time': elapsed_ms,
        'frame_count': self._frame_count
    }
```

#### 测试脚本执行方式

```bash
cd e:\MyProject\DetectNode
python test_main_pipeline.py
```

成功标志：生成 `trackRptResult/tracks.csv` 文件

---

## 8. 目录结构

```
e:\MyProject\DetectNode\
├── CMakeLists.txt                      # C++模块构建配置
├── DetectConfig.h                      # 公共类型定义
├── test_main_pipeline.py               # ✅ 完整链路验证脚本
│
├── PointProcess/                       # [独立工具] PCD仿真数据生成
│   ├── 三圆周运动/output/              # 200帧PCD文件
│   └── 三方向直线飞行/output/          # 48帧PCD文件
│
├── Cluster/                            # [✅已完成] 聚类模块
│   ├── DBSCAN.cpp / .h                 # DBSCAN算法实现
│   ├── bindings/dbscan_binding.cpp     # pybind11绑定
│   └── Cluster.md                      # 算法文档
│
├── TrackLifeMng/                       # [✅已完成] 航迹管理模块
│   ├── TrackManager.cpp / .h           # 核心管理器
│   ├── Track.cpp / .h                  # 单条航迹
│   ├── IdManager.h                     # ID分配器
│   ├── bindings/track_binding.cpp      # ✅ pybind11绑定
│   └── trackLifeMng.md                 # 设计文档
│
├── TrackRpt/                           # [✅已完成] 上报模块
│   ├── ReportManager.cpp / .h          # CSV + UI回调
│   └── trackRpt.md                     # 设计文档
│
├── Main/                               # [✅已完成] 主流程编排层
│   ├── __init__.py
│   ├── main.md                         # 本文档
│   └── mainprocess.py                  # ✅ DetectMainProcess
│
└── UI/                                 # [⚠️部分完成] PyQt5界面
    ├── main.py                         # [需修改] 添加real算法
    ├── core/
    │   ├── interfaces.py               # ✅ TrackingCoreInterface
    │   └── algorithms/
    │       └── real_tracking_core.py   # [❌待创建]
    └── ui/
        └── main_window.py              # [需修改] UID着色
```

---

## 9. 配置参数

### 9.1 聚类参数 (DetectConfig.h)

| 参数 | 值 | 说明 |
|------|-----|------|
| DEFAULT_EPS | 2.0 | 邻域半径（米） |
| DEFAULT_MIN_PTS | 5 | 最小邻域点数 |

### 9.2 航迹参数 (DetectConfig.h)

| 参数 | 值 | 说明 |
|------|-----|------|
| DT | 0.5 | 帧间隔（秒） |
| MAX_VELOCITY | 20.0 | 最大运动速度（m/s） |
| GATE_RADIUS | 10.0 | 波门半径（米） |
| MIN_HITS_CONFIRM | 5 | TENT→CONF阈值 |
| MIN_HITS_REPORT | 8 | CONF→REP阈值 |
| MAX_MISSES | 5 | 最大连续失配次数 |

---

## 10. 注意事项

1. **import顺序**: `cluster_binding` 和 `track_binding` 必须在 `open3d` 之前导入，避免C++扩展符号冲突

2. **错误处理**: C++绑定加载失败时，RealTrackingCore应优雅报错，不崩溃

3. **线程安全**: `process_frame()` 在WorkerThread中调用，需保证线程安全

4. **状态重置**: 用户拖动进度条或切换目录时，调用 `reset()` 重建TrackManager

5. **PointProcess定位**: 该目录仅为UI提供输入数据，不属于主流程代码

6. **测试脚本**: `test_main_pipeline.py` 可独立验证数据链路，不依赖UI

---

## 11. 相关文档索引

| 文档 | 内容 |
|------|------|
| [Cluster.md](../Cluster/Cluster.md) | DBSCAN聚类算法、输入输出格式、参数配置 |
| [trackLifeMng.md](../TrackLifeMng/trackLifeMng.md) | 航迹状态机设计、数据关联、Track类设计 |
| [trackRpt.md](../TrackRpt/trackRpt.md) | ReportManager、CSV格式、UI回调协议 |
| [ui.md](../UI/ui.md) | UI架构、TrackingCoreInterface、数据流 |
| [del.md](../del.md) | 待清理的临时文件清单 |

---

## 12. 快速开始

### 12.1 构建C++扩展

```bash
cd e:\MyProject\DetectNode
mkdir build && cd build
cmake .. -A x64
cmake --build . --config Release
```

### 12.2 验证数据链路

```bash
python test_main_pipeline.py
```

### 12.3 运行UI

```bash
cd UI
python main.py --algorithm real --dir ../PointProcess/三圆周运动/output
```
