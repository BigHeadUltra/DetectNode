# DetectNode

<div align="center">

**基于雷达点云的多目标检测与跟踪系统**

[![C++](https://img.shields.io/badge/C++-17-blue.svg)](https://isocpp.org/)
[![Python](https://img.shields.io/badge/Python-3.8+-yellow.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey.svg)]()

</div>

---

## 项目简介

DetectNode 是一套完整的雷达点云多目标检测与跟踪系统。系统接收 PCD 格式的点云序列文件，通过聚类算法识别目标，对目标进行航迹生命周期管理，并在交互式界面上实时可视化展示目标轨迹。

### 应用场景

- 无人机群检测与跟踪
- 雷达点云数据处理
- 多目标跟踪(MTT)算法研究
- 点云聚类可视化分析

---

## 核心特性

### 算法能力

- **DBSCAN 聚类** - 基于密度的空间聚类，无需预设聚类数量，自动过滤噪声
- **航迹生命周期管理** - 五态状态机(TENT/CONF/REP/COAST/TERM)实现完整的航迹管理
- **数据关联** - 基于速度方向择优的最近邻关联算法
- **COAST 外推** - 目标丢失时的轨迹维持机制

### 工程特性

- **C++/Python 混合架构** - 核心算法 C++ 实现，通过 pybind11 暴露给 Python
- **高性能计算** - KD-Tree 空间索引加速邻域搜索
- **交互式可视化** - PyQt5 + Open3D 实现的三窗口同步播放界面
- **仿真数据生成** - 内置多种场景的点云数据生成工具

### 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                        UI 界面层                            │
│          PyQt5 + Open3D 交互式三窗口可视化                   │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                      主流程编排层                            │
│              Main 模块 (Python + pybind11)                  │
└──────┬──────────────────┬───────────────────────┬───────────┘
       │                  │                       │
┌──────▼──────┐   ┌───────▼───────┐   ┌───────────▼───────────┐
│  Cluster    │   │ TrackLifeMng  │   │      TrackRpt         │
│  聚类模块   │   │  航迹管理模块  │   │    上报管理模块        │
│   (C++)     │   │    (C++)      │   │      (C++)            │
└─────────────┘   └───────────────┘   └───────────────────────┘
```

---

## 目录结构

```
DetectNode/
├── Cluster/              # 聚类模块 (C++)
│   ├── DBSCAN.cpp/h     # DBSCAN 算法实现
│   ├── KDTree.h         # KD-Tree 空间索引
│   └── Cluster.md       # 模块详细文档
│
├── TrackLifeMng/        # 航迹管理模块 (C++)
│   ├── TrackManager.*   # 航迹管理器
│   ├── Track.*          # 航迹对象
│   ├── IdManager.h      # ID 分配器
│   └── trackLifeMng.md  # 模块详细文档
│
├── TrackRpt/            # 上报管理模块 (C++)
│   ├── ReportManager.*  # 上报管理器
│   └── trackRpt.md      # 模块详细文档
│
├── Main/                # 主流程模块 (Python)
│   ├── mainprocess.py   # 主流程编排
│   └── main.md          # 模块文档
│
├── UI/                  # 可视化界面 (Python)
│   ├── main.py          # 界面入口
│   ├── core/            # 核心业务逻辑
│   ├── ui/              # UI 组件
│   ├── utils/           # 工具类
│   └── ui.md            # 模块文档
│
├── PointProcess/        # 点云仿真数据生成
│   ├── 三圆周运动/
│   ├── 三方向直线飞行/
│   ├── 单目标直线飞行/
│   └── 螺旋飞行/
│
├── bindings/            # pybind11 绑定层
├── TEST/                # 单元测试
├── DetectConfig.h       # 公共配置与类型定义
└── CMakeLists.txt       # CMake 构建配置
```

---

## 快速开始

### 环境要求

| 依赖项 | 版本要求 |
|--------|----------|
| Windows | 10/11 |
| Python | 3.8+ |
| CMake | 3.10+ |
| C++ 编译器 | 支持 C++17 |

### 安装依赖

**Python 依赖：**

```bash
cd UI
pip install -r requirements.txt
```

主要依赖包：
- PyQt5
- Open3D (>=0.13.0)
- NumPy
- natsort

**C++ 依赖：**

- pybind11 (通过 CMake 自动下载)

### 编译与运行

#### 方式一：使用批处理脚本（推荐）

```bash
# 编译 C++ 模块并启动 UI
run_ui.bat
```

#### 方式二：手动编译

```bash
# 1. 创建构建目录
mkdir build
cd build

# 2. 配置 CMake
cmake .. -Dpybind11_DIR=<pybind11_path>

# 3. 编译
cmake --build .

# 4. 运行 UI
cd ../UI
python main.py
```

---

## 配置参数

### 聚类参数 (DetectConfig.h)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `DEFAULT_EPS` | 2.0 m | 邻域半径 |
| `DEFAULT_MIN_PTS` | 5 | 最小邻域点数 |

### 航迹参数 (DetectConfig.h)

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `DT` | 0.5 s | 帧间隔 |
| `MAX_VELOCITY` | 20.0 m/s | 最大速度 |
| `GATE_RADIUS` | 10.0 m | 波门半径 |
| `MIN_HITS_CONFIRM` | 5 | 暂态→确认阈值 |
| `MIN_HITS_REPORT` | 8 | 确认→上报阈值 |
| `MAX_MISSES` | 5 | 最大连续失配次数 |

---

## 模块文档

详细的技术文档请参考各模块下的 `.md` 文件：

| 模块 | 文档 |
|------|------|
| 聚类算法 | [Cluster/Cluster.md](Cluster/Cluster.md) |
| 航迹管理 | [TrackLifeMng/trackLifeMng.md](TrackLifeMng/trackLifeMng.md) |
| 上报管理 | [TrackRpt/trackRpt.md](TrackRpt/trackRpt.md) |
| 主流程 | [Main/main.md](Main/main.md) |
| UI 界面 | [UI/ui.md](UI/ui.md) |

---

## 仿真数据

项目内置多种场景的点云数据生成工具：

| 场景 | 目录 | 描述 |
|------|------|------|
| 三圆周运动 | `PointProcess/三圆周运动/` | 3 个目标做圆周运动 |
| 三方向直线飞行 | `PointProcess/三方向直线飞行/` | 3 个目标沿不同方向直线飞行 |
| 单目标直线飞行 | `PointProcess/单目标直线飞行/` | 单个目标直线飞行 |
| 螺旋飞行 | `PointProcess/螺旋飞行/` | 目标做螺旋上升运动 |

生成仿真数据：

```bash
cd PointProcess/<场景目录>
python generate.py
```

---

## 技术亮点

### 1. 高性能聚类算法

- KD-Tree 空间索引将邻域查询从 O(N²) 优化至 O(N log N)
- 距离计算使用平方比较，避免开方运算
- 邻域结果缓存，避免重复查询

### 2. 完整的航迹生命周期

```
TENT (暂态) → CONF (确认) → REP (上报) → COAST (维持) → TERM (终止)
```

- 8 帧延迟上报机制，过滤虚警
- 速度方向择优关联，提高跟踪精度
- COAST 外推维持，处理目标短暂丢失

### 3. 专业的可视化界面

- 三窗口同步显示：原始点云 / 聚类结果 / 跟踪轨迹
- 按航迹 ID 颜色编码，直观区分不同目标
- 支持播放、暂停、跳转、帧回退等操作

### 4. 模块化设计

- C++ 核心算法通过 pybind11 暴露，兼顾性能与易用性
- 各模块职责单一，接口清晰
- 完整的单元测试覆盖

---

## 开发指南

### 运行测试

```bash
# C++ 单元测试
cd build
ctest

# Python 测试
cd TEST/Main
python test_main_pipeline.py
```

### 项目构建

```bash
# 使用 CMake 构建
mkdir build && cd build
cmake ..
cmake --build .
```

---

## 项目优势

| 特性 | 说明 |
|------|------|
| **完整流程** | 从数据生成到可视化展示的端到端解决方案 |
| **高性能** | C++ 核心算法 + KD-Tree 加速 |
| **易扩展** | 模块化设计，便于集成新算法 |
| **专业文档** | 每个模块都有详细的技术文档 |
| **仿真支持** | 内置多种场景的数据生成工具 |
| **交互友好** | 直观的三窗口可视化界面 |

---

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

---

## 相关链接

- [项目文档](detectNode.md)
- [问题反馈](https://github.com/BigHeadUltra/DetectNode/issues)

---

<div align="center">

**DetectNode** - 雷达点云多目标检测与跟踪系统

</div>
