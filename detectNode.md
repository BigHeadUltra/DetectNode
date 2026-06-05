# DetectNode 点云检测跟踪系统

> **版本**: v2.2  
> **更新日期**: 2026-06-06  
> **状态**: 正式发布

---

## 项目简介

DetectNode 是一个基于雷达点云的多目标检测与跟踪系统。系统接收PCD格式的点云序列文件，通过聚类算法识别目标，然后对目标进行航迹管理，最终在UI界面上可视化展示目标轨迹。

### 核心功能

- **点云聚类**: 使用DBSCAN算法对三维点云进行聚类，识别多个空间目标
- **航迹管理**: 对聚类结果进行航迹生命周期管理，包括创建、确认、跟踪、终止
- **数据上报**: 将跟踪结果保存为CSV文件并实时回调给UI
- **可视化界面**: PyQt5 + Open3D实现的交互式界面，支持播放、暂停、跳转等操作
- **仿真数据生成**: 提供多种场景的PCD点云数据生成工具

---

## 系统架构

### 模块划分

| 模块 | 语言 | 职责 |
|------|------|------|
| **PointProcess** | Python | PCD仿真数据生成工具（独立模块） |
| **Cluster** | C++ | DBSCAN聚类算法，输出簇中心 |
| **TrackLifeMng** | C++ | 航迹生命周期管理、数据关联、状态机 |
| **TrackRpt** | C++ | 航迹数据上报、CSV持久化、UI回调 |
| **Main** | Python/C++ | 主流程编排、模块绑定、算法集成 |
| **UI** | Python | PyQt5界面、点云渲染、轨迹可视化 |

### 数据流程

```
PCD文件序列 → Open3D读取 → 原始点云(N,3)
    ↓
Cluster模块(DBSCAN聚类) → 簇中心(M,3)
    ↓
TrackLifeMng模块(航迹管理) → 航迹状态更新
    ↓
TrackRpt模块(上报管理) → CSV保存 + UI回调
    ↓
UI界面(按UID颜色绘制轨迹)
```

---

## 核心模块说明

### Cluster 聚类模块
- **功能**: 基于DBSCAN密度聚类算法，对单帧点云进行目标检测
- **输出**: 簇中心点坐标及标签
- **特点**: 无监督学习、噪声过滤、形状无关、KD-Tree加速

### TrackLifeMng 航迹管理模块
- **功能**: 多目标跟踪系统(MTT)的核心组件
- **输出**: 带唯一ID的航迹数据
- **特点**: 五态状态机(TENT/CONF/REP/COAST/TERM)、速度方向择优、COAST外推维持

### TrackRpt 上报管理模块
- **功能**: 航迹数据的输出网关
- **输出**: CSV文件 + UI实时回调
- **特点**: 数据持久化、实时转发、格式标准化

### UI 可视化模块
- **功能**: 交互式播放界面
- **特点**: 左右窗口同步显示、轨迹残留、多算法支持

---

## 快速开始

### 环境要求

- Windows 10/11
- Python 3.8+
- CMake 3.10+
- C++17 兼容编译器

### 依赖库

**Python**:
- PyQt5
- Open3D (>=0.13.0)
- NumPy
- natsort

**C++**:
- pybind11 (用于Python绑定)

### 运行方式

1. **编译C++模块**
```bash
mkdir build && cd build
cmake ..
cmake --build .
```

2. **运行UI界面**
```bash
cd UI
python main.py
```

或直接运行批处理脚本：
```bash
run_ui.bat
```

---

## 目录结构

```
DetectNode/
├── Cluster/              # 聚类模块(C++)
│   ├── DBSCAN.cpp/h     # DBSCAN算法实现
│   ├── KDTree.h         # KD-Tree空间索引
│   ├── PCDReader.cpp/h  # PCD文件读取
│   └── Cluster.md       # 聚类模块文档
├── TrackLifeMng/        # 航迹管理模块(C++)
│   ├── TrackManager.cpp/h
│   ├── Track.cpp/h
│   ├── IdManager.h
│   └── trackLifeMng.md
├── TrackRpt/            # 上报管理模块(C++)
│   ├── ReportManager.cpp/h
│   └── trackRpt.md
├── Main/                # 主流程模块(Python)
│   ├── mainprocess.py
│   └── main.md
├── UI/                  # UI界面(Python)
│   ├── main.py
│   └── ui.md
├── PointProcess/        # 点云仿真数据生成
│   ├── 三圆周运动/
│   ├── 三方向直线飞行/
│   ├── 单目标直线飞行/
│   └── 螺旋飞行/
├── DetectConfig.h       # 公共配置与类型定义
├── CMakeLists.txt       # CMake构建配置
└── detectNode.md        # 本文档
```

---

## 配置参数

### 聚类参数 (DetectConfig.h)
- `DEFAULT_EPS = 2.0`: 邻域半径(米)
- `DEFAULT_MIN_PTS = 5`: 最小邻域点数

### 航迹参数 (DetectConfig.h)
- `DT = 0.5`: 帧间隔(秒)
- `MAX_VELOCITY = 20.0`: 最大速度(m/s)
- `GATE_RADIUS = 10.0`: 波门半径(米)
- `MIN_HITS_CONFIRM = 5`: 暂态→确认阈值
- `MIN_HITS_REPORT = 8`: 确认→上报阈值
- `MAX_MISSES = 5`: 最大连续失配次数

---

## 关联文档

详细模块文档请参考各文件夹下的md文件：

- [Cluster模块文档](Cluster/Cluster.md)
- [航迹管理模块文档](TrackLifeMng/trackLifeMng.md)
- [上报管理模块文档](TrackRpt/trackRpt.md)
- [主流程架构文档](Main/main.md)
- [UI架构文档](UI/ui.md)

---

## 许可证

Copyright © 2026 DetectNode Team
