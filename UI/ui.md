# 点云播放与轨迹跟踪演示系统 - UI 架构设计文档

> **版本**: v2.1  
> **更新日期**: 2026-06-04  
> **作者**: 系统架构组  
> **状态**: 已实现  

---

## 目录

- [1. 文档概述](#1-文档概述)
- [2. 系统架构](#2-系统架构)
  - [2.1 整体架构图](#21-整体架构图)
  - [2.2 模块职责划分](#22-模块职责划分)
  - [2.3 数据流图](#23-数据流图)
- [3. 核心接口定义](#3-核心接口定义)
  - [3.1 算法抽象接口 (TrackingCoreInterface)](#31-算法抽象-interface)
  - [3.2 数据模型](#32-数据模型)
  - [3.3 UI 组件接口](#33-ui-组件接口)
- [4. 模块详细设计](#4-模块详细设计)
  - [4.1 Open3DWidget - 3D 可视化组件](#41-open3dwidget)
  - [4.2 WorkerThread - 工作线程](#42-workerthread)
  - [4.3 MainWindow - 主窗口](#43-mainwindow)
  - [4.4 PlaybackController - 播放控制器](#44-playbackcontroller)
- [5. 关键机制设计](#5-关键机制设计)
  - [5.1 生产者-消费者队列](#51-生产者-消费者队列)
  - [5.2 图像残留（轨迹累积）机制](#52-图像残留轨迹累积机制)
  - [5.3 同步显示与帧同步](#53-同步显示与帧同步)
  - [5.4 任务取消与恢复机制](#54-任务取消与恢复机制)
- [6. 交互逻辑规范](#6-交互逻辑规范)
  - [6.1 播放流程](#61-播放流程)
  - [6.2 进度条拖拽](#62-进度条拖拽)
  - [6.3 模式切换](#63-模式切换)
  - [6.4 目录切换](#64-目录切换)
- [7. UI 视觉规范](#7-ui-视觉规范)
  - [7.1 布局结构](#71-布局结构)
  - [7.2 视口配置](#72-视口配置)
  - [7.3 点云样式](#73-点云样式)
  - [7.4 样式表 (QSS) 规范](#74-样式表-qss-规范)
- [8. 性能优化策略](#8-性能优化策略)
- [9. 错误处理与日志](#9-错误处理与日志)
- [10. 配置管理](#10-配置管理)
- [11. 扩展性与维护性](#11-扩展性与维护性)
- [12. 测试要点](#12-测试要点)
- [附录 A: 文件结构建议](#附录-a-文件结构建议)
- [附录 B: 常见问题 (FAQ)](附录-b-常见问题-faq)

---

## 1. 文档概述

### 1.1 项目背景

本项目为点云数据处理系统的**可视化演示模块**，用于：
- 播放 PCD（Point Cloud Data）格式的点云序列文件
- 实时展示核心跟踪算法的处理结果
- 提供交互式控制界面，支持预览、播放、暂停、跳转等操作
- 验证和调试跟踪算法的效果

### 1.2 设计目标

| 目标 | 描述 | 优先级 |
|------|------|--------|
| **解耦性** | UI 层与核心算法完全隔离，通过标准接口通信 | P0 |
| **响应性** | UI 操作不卡顿，算法在后台线程执行 | P0 |
| **同步性** | 左右窗口显示严格同步 | P0 |
| **可扩展性** | 易于替换算法实现、添加新功能 | P1 |
| **健壮性**完善的错误处理和异常恢复机制 | P1 |
| **美观性** | 现代化扁平风格界面 | P2 |

### 1.3 适用范围

- **目标用户**：算法工程师、测试工程师、产品经理
- **运行环境**：Windows 10/11, Python 3.8+
- **依赖库**：PyQt5, Open3D (>=0.13.0), NumPy, natsort

### 1.4 核心原则

#### 原则 1：算法无关性（Algorithm Agnostic）
```
UI 层 ──→ 抽象接口 ←── 具体算法实现
   ↑                      ↓
   └────── 依赖反转 ──────┘
```
- UI 模块**不导入**任何具体算法模块
- 通过依赖注入（Dependency Injection）方式传入算法实例
- 支持运行时动态切换算法实现

#### 原则 2：线程安全边界（Thread Safety Boundary）
```
┌─────────────────────────────────────────────┐
│              主线程 (Main Thread)             │
│  • UI 事件处理                               │
│  • Open3D Visualizer 操作（非线程安全）       │
│  • 信号槽连接与 UI 更新                       │
└──────────────────┬──────────────────────────┘
                   │ Queue + Signals
┌──────────────────▼──────────────────────────┐
│            工作线程 (Worker Thread)            │
│  • PCD 文件 I/O                              │
│  • 算法计算（CPU 密集型）                     │
│  • 数据预处理                                │
└─────────────────────────────────────────────┘
```

#### 原则 3：数据所有权明确（Data Ownership）
- **原始点云数据**：由 `WorkerThread` 加载，通过信号传递后，接收方负责释放
- **几何体对象（Open3D Geometry）**：仅在主线程创建和销毁
- **缓存数据**：统一由 `PlaybackController` 管理

---

## 2. 系统架构

### 2.1 整体架构图

```
┌──────────────────────────────────────────────────────────────────┐
│                          MainWindow                               │
│  ┌─────────────────────┐    ┌─────────────────────┐             │
│  │     Left Panel      │    │    Right Panel      │             │
│  │  ┌───────────────┐  │    │  ┌───────────────┐  │             │
│  │  │ Open3DWidget   │  │    │  │ Open3DWidget   │  │             │
│  │  │ (原始点云)      │  │    │  │ (跟踪结果)      │  │             │
│  │  └───────────────┘  │    │  └───────────────┘  │             │
│  │  ┌───────────────┐  │    └─────────────────────┘             │
│  │  │ ControlPanel   │  │                                        │
│  │  │ - 目录选择      │  │                                        │
│  │  │ - 进度条        │  │    ┌─────────────────────┐             │
│  │  │ - 播放/暂停     │  │    │  PlaybackController  │             │
│  │  │ - 残留复选框    │────┼──►│ - 帧管理            │             │
│  │  │ - 模式切换      │  │    │ - 状态机            │             │
│  │  │ - 帧计数标签    │  │    │ - 缓存管理          │             │
│  │  └───────────────┘  │    └──────────┬──────────┘             │
└─────────────────────────────────────────────┼────────────────────┘
                                              │
                                              ▼
                              ┌──────────────────────────┐
                              │      WorkerThread         │
                              │  ┌────────────────────┐  │
                              │  │ TaskQueue           │  │
                              │  │ (生产者-消费者队列)  │  │
                              │  └──────────┬─────────┘  │
                              │             ▼             │
                              │  ┌────────────────────┐  │
                              │  │ Algorithm Executor  │  │
                              │  │ (调用 TrackingCore)  │  │
                              │  └────────────────────┘  │
                              └──────────┬───────────────┘
                                         │
                                         ▼
                              ┌──────────────────────────┐
                              │  TrackingCoreInterface    │
                              │  (算法抽象层)              │
                              └──────────────────────────┘
                                         ▲
                                         │ implements
                              ┌──────────────────────────┐
                              │  DummyTrackingCore        │
                              │  CppTrackingCore (pybind) │
                              │  CustomTrackingCore       │
                              └──────────────────────────┘
```

### 2.2 模块职责划分

| 模块名 | 职责 | 所属线程 | 依赖 |
|--------|------|----------|------|
| **MainWindow** | 主窗口布局、组件组装、全局事件协调 | 主线程 | 所有 UI 组件 |
| **Open3DWidget** | 封装 Open3D Visualizer，提供 3D 渲染能力 | 主线程 | open3d, PyQt5 |
| **ControlPanel** | 用户交互控件（按钮、滑块、复选框等） | 主线程 | PyQt5 |
| **PlaybackController** | 播放状态管理、帧序列控制、缓存管理 | 主线程 | 无（纯逻辑） |
| **WorkerThread** | 后台任务执行、算法调用、文件 I/O | 工作线程 | TrackingCoreInterface |
| **TrackingCoreInterface** | 算法抽象接口定义 | 工作线程 | numpy |
| **ConfigManager** | 配置参数加载与管理 | 主线程 | json |

### 2.3 数据流图

#### 正常播放流程数据流

```
用户点击"播放"
     │
     ▼
MainWindow.slot_play_clicked()
     │
     ▼
PlaybackController.start_playback()
     │ 生成 Task(frame_id=current, mode=PLAY, clear=True)
     ▼
WorkerThread.enqueue(task)
     │
     ▼  [工作线程]
WorkerThread.run()
     │  1. 从队列取出 task
     │  2. 加载 PCD → points: np.ndarray
     │  3. if mode == PLAY:
     │     result = tracking_core.process_frame(points, timestamp)
     │  4. 发射信号 result_ready(points, result, elapsed_ms)
     │
     ▼  [主线程]
MainWindow.slot_result_received(points, result, elapsed_ms)
     │
     ├─▶ LeftOpen3DWidget.update_cloud(points)
     ├─▶ RightOpen3DWidget.update_tracking(result)
     ├─▶ StatusBar.update(elapsed_ms)
     └─▶ if still_playing:
          PlaybackController.advance_to_next_frame()
               └─▶ 递归调用 enqueue(task_for_next_frame)
```

---

## 3. 核心接口定义

### 3.1 算法抽象接口 (TrackingCoreInterface)

```python
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
import numpy as np
from dataclasses import dataclass
from enum import Enum


class AlgorithmState(Enum):
    """算法状态枚举"""
    UNINITIALIZED = "uninitialized"   # 未初始化
    READY = "ready"                   # 就绪，可接受数据
    PROCESSING = "processing"         # 处理中
    ERROR = "error"                   # 出错
    STOPPED = "stopped"               # 已停止


@dataclass
class TrackedObject:
    """
    被跟踪的目标对象
    
    Attributes:
        uid: 唯一标识符（整型或字符串）
        points: 属于该目标的所有点云坐标 (M, 3)
        center: 目标中心点坐标 (x, y, z)
        velocity: 可选的速度向量 (vx, vy, vz)
        metadata: 扩展元数据字典
    """
    uid: int
    points: np.ndarray           # shape: (M, 3), dtype: float64
    center: tuple                # (x, y, z)
    velocity: Optional[tuple] = None  # (vx, vy, vz)
    metadata: Dict[str, Any] = field(default_factory=dict)  # 扩展元数据


@dataclass
class TrackingResult:
    """
    单帧跟踪结果

    Attributes:
        frame_id: 帧序号（从 0 开始）
        objects: 当前帧检测到的所有目标列表
        timestamp: 时间戳（秒）
        processing_time: 算法内部耗时（毫秒）
        success: 是否成功处理
        error_message: 错误信息（如果失败）
        metadata: 扩展元数据（如 centroids 聚类质心, labels 标签数组）
    """
    frame_id: int
    objects: List[TrackedObject]
    timestamp: float
    processing_time: float = 0.0
    success: bool = True
    error_message: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


class TrackingCoreInterface(ABC):
    """
    跟踪算法核心抽象接口
    
    设计原则：
    1. 接口最小化：只暴露必要的方法
    2. 生命周期管理：支持初始化/重置/销毁
    3. 状态可查：外部可查询算法内部状态
    4. 异常透明：通过返回值传递错误，不抛异常到 UI
    
    使用示例：
        >>> core = DummyTrackingCore()
        >>> core.initialize(config={'max_objects': 100})
        >>> result = core.process_frame(points, timestamp=0.0)
        >>> core.reset()
        >>> core.shutdown()
    """
    
    @abstractmethod
    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        """
        初始化算法（分配资源、加载模型等）
        
        Args:
            config: 算法配置参数字典
            
        Returns:
            是否初始化成功
            
        Note:
            - 必须在使用 process_frame 之前调用
            - 可多次调用（先 shutdown 再 initialize）
        """
        pass
    
    @abstractmethod
    def process_frame(self, frame_points: np.ndarray, timestamp: float) -> TrackingResult:
        """
        处理单帧点云数据
        
        Args:
            frame_points: 输入点云数组，shape=(N, 3)，dtype=float64
                         坐标系：X-前, Y-左, Z-上（或自定义）
            timestamp: 当前时间戳（秒），单调递增
                        
        Returns:
            TrackingResult: 包含所有被跟踪目标的结果对象
            
        Raises:
            不应抛出异常，通过 TrackingResult.success=False 返回错误
            
        Thread Safety:
            此方法会在工作线程中调用，必须保证线程安全
            （如果内部有共享状态，需加锁）
        """
        pass
    
    @abstractmethod
    def reset(self) -> None:
        """
        重置算法内部状态（不清除资源）
        
        Use case:
        - 用户拖动进度条回退时调用
        - 切换目录时调用
        - 从头开始播放时调用
        """
        pass
    
    @abstractmethod
    def get_state(self) -> AlgorithmState:
        """
        查询当前算法状态
        
        Returns:
            AlgorithmState 枚举值
        """
        pass
    
    @abstractmethod
    def shutdown(self) -> None:
        """
        释放资源（析构）
        
        Note:
            - 程序退出前必须调用
            - 调用后不可再使用 process_frame
        """
        pass
    
    def get_info(self) -> Dict[str, Any]:
        """
        获取算法信息（可选实现）
        
        Returns:
            包含算法名称、版本、参数等信息的字典
        """
        return {
            'name': self.__class__.__name__,
            'version': '1.0.0',
            'description': 'Base tracking algorithm'
        }
```

### 3.2 数据模型

```python
@dataclass
class FrameData:
    """
    帧数据容器（在工作线程和主线程间传递）
    
    设计说明：
    - 只包含纯数据和元数据，不包含 Open3D 对象
    - 支持 pickle 序列化（如果未来需要进程间通信）
    """
    frame_id: int
    points: np.ndarray              # 原始点云 (N, 3)
    file_path: str                  # 源文件路径
    timestamp: float                # 时间戳
    load_time_ms: float = 0.0       # 文件加载耗时


@dataclass  
class Task:
    """
    工作任务单元
    """
    frame_id: int
    file_path: str
    mode: str                       # 'preview' 或 'play'
    timestamp: float
    priority: int = 0               # 优先级（数字越大越优先）


@dataclass
class TaskResult:
    """
    任务执行结果（通过信号从工作线程传回主线程）
    """
    success: bool
    frame_id: int
    frame_data: Optional[FrameData] = None
    tracking_result: Optional[TrackingResult] = None
    total_elapsed_ms: float = 0.0   # 总耗时（加载+算法）
    error_message: str = ""
    cancelled: bool = False         # 是否被取消
```

### 3.3 UI 组件接口

```python
from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore import pyqtSignal
import open3d as o3d


class IVisualizerWidget(QWidget):
    """
    3D 可视化组件接口（抽象基类）
    
    职责：
    - 封装 Open3D Visualizer 的生命周期
    - 提供 add/remove/update geometry 的简化 API
    - 处理鼠标键盘事件的转发
    """
    
    # 信号定义
    signal_view_changed = pyqtSignal()  # 视角变化时发射
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._visualizer = None
        self._geometry_cache = {}  # name -> geometry
    
    def initialize_visualizer(self):
        """创建并初始化 Open3D Visualizer"""
        raise NotImplementedError
    
    def cleanup(self):
        """销毁 Visualizer，释放资源"""
        raise NotImplementedError
    
    def clear_all_geometries(self):
        """清除所有几何体"""
        raise NotImplementedError
    
    def add_point_cloud(self, name: str, points: np.ndarray, 
                       colors: np.ndarray = None, **kwargs):
        """
        添加点云几何体
        
        Args:
            name: 唯一标识符（用于后续更新/删除）
            points: 点坐标 (N, 3)
            colors: 点颜色 (N, 3), 范围 [0, 1], 可选
            **kwargs: 其他参数（point_size等）
        """
        raise NotImplementedError
    
    def update_point_cloud(self, name: str, points: np.ndarray,
                          colors: np.ndarray = None):
        """更新已存在的点云（高性能，避免重建）"""
        raise NotImplementedError
    
    def remove_geometry(self, name: str):
        """按名称删除几何体"""
        raise NotImplementedError
    
    def add_line_set(self, name: str, lines, colors):
        """添加线段集合（用于绘制轨迹线）"""
        raise NotImplementedError
    
    def add_text_3d(self, name: str, text: str, position: tuple):
        """添加 3D 文本标签"""
        raise NotImplementedError
    
    def view_all(self):
        """自动调整视角以显示所有几何体"""
        raise NotImplementedError
    
    def set_background(self, color: tuple):
        """设置背景颜色"""
        raise NotImplementedError
    
    def capture_screen(self) -> np.ndarray:
        """截取当前画面（用于录制/导出）"""
        raise NotImplementedError
```

---

## 4. 模块详细设计

### 4.1 Open3DWidget

#### 4.1.1 类定义

```python
class Open3DWidget(QWidget, IVisualizerWidget):
    """
    Open3D 可视化组件 - 将 Open3D Visualizer 嵌入 PyQt5 窗口
    
    实现方案：
    使用 Open3D 的 offscreen rendering + QOpenGLWidget 方式嵌入。
    （避免使用 create_window_to_name 方法，该方法在不同平台不稳定）
    
    推荐方案（Open3D >= 0.17.0）：
    - 使用 o3d.visualization.render_options 配置渲染参数
    - 通过 QWidget::winId() 获取原生窗口句柄
    - 或者采用 OffscreenRenderer + QLabel 显示的方式（最稳定）
    
    线程安全约束：
    ⚠️ 所有 Visualizer 方法必须在主线程调用！
    """
    
    # ... 实现细节见后续章节 ...
```

#### 4.1.2 关键实现要点

**方案 A：QWindow 嵌入方式（推荐，Open3D >= 0.15.0）**

```python
def _setup_embedded_visualizer(self):
    """将 Open3D Visualizer 嵌入 PyQt5 Widget"""
    # 1. 创建不可见的 QWindow 作为容器
    self._container = QWidget(self)
    layout = QVBoxLayout(self)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(self._container)
    
    # 2. 创建 Open3D Visualizer 并绑定到窗口
    self._visualizer = o3d.visualization.Visualizer()
    self._visualizer.create_window(
        window_name='embed',
        width=self.width(),
        height=self.height(),
        visible=False
    )
    
    # 3. 获取底层窗口句柄并 reparent
    # （平台相关代码，Windows 下使用 win32api）
    self._reparent_window()
    
    # 4. 配置渲染选项
    self._configure_render_options()
```

**方案 B：Offscreen Renderer + QLabel（最稳定，推荐用于生产环境）**

```python
def _setup_offscreen_renderer(self):
    """使用离屏渲染方式（100% 稳定，无平台兼容问题）"""
    from open3d.visualization import rendering
    
    self._renderer = rendering.OffscreenRenderer(width, height)
    self._scene = rendering.Open3DScene(self._renderer)
    
    # 用 QLabel 显示渲染结果
    self._display_label = QLabel(self)
    self._display_label.setAlignment(Qt.AlignCenter)
    
    # 定时器驱动刷新
    self._refresh_timer = QTimer(self)
    self._refresh_timer.timeout.connect(self._render_frame)
    self._refresh_timer.start(33)  # ~30 FPS
```

#### 4.1.3 性能优化策略

| 场景 | 优化方法 | 预期效果 |
|------|----------|----------|
| 大规模点云 (>10万点) | 使用 `PointCloud.down_sample()` 降低分辨率 | 渲染帧率提升 50%+ |
| 高频更新 | 使用 `update_point_cloud()` 替代 remove+add | 减少 GPU 资源申请 |
| 多目标显示 | 合并同色点云为单个 Geometry 对象 | 减少 Draw Call |
| 残留模式 | 设置 `max_geometries` 上限，超出时合并旧帧 | 内存可控 |

### 4.2 WorkerThread

#### 4.2.1 类定义

```python
from PyQt5.QtCore import QThread, QObject, pyqtSignal
from queue import Queue, Empty
import threading
import time


class WorkerSignals(QObject):
    """工作线程信号集合"""
    result_ready = pyqtSignal(object)       # TaskResult
    progress_update = pyqtSignal(int, int)  # current, total
    error_occurred = pyqtSignal(str)        # error message
    status_changed = pyqtSignal(str)        # status text
    started = pyqtSignal()
    finished = pyqtSignal()
    cancelled = pyqtSignal()


class WorkerThread(QThread):
    """
    后台工作线程 - 负责执行耗时的算法计算
    
    设计特点：
    1. 任务队列模式：支持任务排队和优先级
    2. 取消机制：支持优雅取消（检查标志位）和强制取消（清空队列）
    3. 状态报告：实时反馈处理进度
    4. 异常安全：捕获所有异常，不会导致线程崩溃
    """
    
    def __init__(self, tracking_core: TrackingCoreInterface, parent=None):
        super().__init__(parent)
        
        # 核心组件
        self._core = tracking_core
        self._signals = WorkerSignals()
        self._task_queue = Queue(maxsize=100)  # 有界队列，防止内存溢出
        
        # 状态标志（threading.Event 是原子操作，线程安全）
        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # 默认不暂停
        
        # 运行状态
        self._is_running = False
        self._current_task = None
        self._lock = threading.Lock()
    
    # ========== 公共 API ==========
    
    def enqueue_task(self, task: Task) -> bool:
        """
        添加任务到队列
        
        Returns:
            True: 成功入队
            False: 队列已满（应提示用户稍后重试）
        """
        try:
            self._task_queue.put_nowait(task)
            return True
        except Full:
            return False
    
    def cancel_current(self):
        """请求取消当前正在执行的任务"""
        self._cancel_event.set()
    
    def cancel_all(self):
        """取消所有待执行任务 + 请求取消当前任务"""
        # 1. 清空队列
        while not self._task_queue.empty():
            try:
                self._task_queue.get_nowait()
            except Empty:
                break
        
        # 2. 通知当前任务取消
        self._cancel_event.set()
    
    def pause(self):
        """暂停处理（当前任务会继续完成，但不开始新任务）"""
        self._pause_event.clear()
    
    def resume(self):
        """恢复处理"""
        self._pause_event.set()
    
    def clear_queue(self):
        """仅清空队列，不影响当前任务"""
        while not self._task_queue.empty():
            try:
                self._task_queue.get_nowait()
            except Empty:
                break
    
    @property
    def signals(self) -> WorkerSignals:
        return self._signals
    
    @property
    def is_processing(self) -> bool:
        with self._lock:
            return self._current_task is not None
    
    @property
    def queue_size(self) -> int:
        return self._task_queue.qsize()
    
    # ========== 线程主循环 ==========
    
    def run(self):
        """线程入口函数（不要直接调用，用 start()）"""
        self._is_running = True
        self._signals.started.emit()
        self._signals.status_changed.emit("Worker started")
        
        try:
            while self._is_running:
                # 检查暂停
                self._pause_event.wait()
                
                # 取出任务（带超时，以便检查 is_running）
                try:
                    task = self._task_queue.get(timeout=0.1)
                except Empty:
                    continue
                
                # 执行任务
                result = self._execute_task(task)
                
                # 发送结果（如果在取消状态且不需要结果则跳过）
                if not result.cancelled or result.frame_data is not None:
                    self._signals.result_ready.emit(result)
                    
        except Exception as e:
            self._signals.error_occurred.emit(f"Worker crashed: {str(e)}")
        finally:
            self._is_running = False
            self._signals.finished.emit()
    
    def _execute_task(self, task: Task) -> TaskResult:
        """执行单个任务（内部方法）"""
        start_time = time.time()
        
        with self._lock:
            self._current_task = task
        
        try:
            # 检查取消
            if self._cancel_event.is_set():
                return TaskResult(success=False, frame_id=task.frame_id,
                                 cancelled=True)
            
            # Step 1: 加载 PCD 文件
            self._signals.status_changed.emit(
                f"Loading frame {task.frame_id}..."
            )
            
            pcd = o3d.io.read_point_cloud(task.file_path)
            points = np.asarray(pcd.points)
            load_time = (time.time() - start_time) * 1000
            
            # 再次检查取消
            if self._cancel_event.is_set():
                return TaskResult(success=False, frame_id=task.frame_id,
                                 cancelled=True)
            
            # Step 2: 执行算法（如果是播放模式）
            tracking_result = None
            if task.mode == 'play':
                self._signals.status_changed.emit(
                    f"Processing frame {task.frame_id}..."
                )
                tracking_result = self._core.process_frame(
                    points, task.timestamp
                )
                
                if not tracking_result.success:
                    return TaskResult(
                        success=False,
                        frame_id=task.frame_id,
                        error_message=tracking_result.error_message
                    )
            
            # 计算总耗时
            total_elapsed = (time.time() - start_time) * 1000
            
            # 构建成功结果
            frame_data = FrameData(
                frame_id=task.frame_id,
                points=points,
                file_path=task.file_path,
                timestamp=task.timestamp,
                load_time_ms=load_time
            )
            
            return TaskResult(
                success=True,
                frame_id=task.frame_id,
                frame_data=frame_data,
                tracking_result=tracking_result,
                total_elapsed_ms=total_elapsed
            )
            
        except FileNotFoundError as e:
            return TaskResult(
                success=False, frame_id=task.frame_id,
                error_message=f"File not found: {task.file_path}"
            )
        except Exception as e:
            return TaskResult(
                success=False, frame_id=task.frame_id,
                error_message=f"Processing error: {str(e)}"
            )
        finally:
            with self._lock:
                self._current_task = None
            self._cancel_event.clear()  # 重置取消标志
    
    def stop(self):
        """请求线程退出（应在析构时调用）"""
        self._is_running = False
        self._cancel_event.set()
        self._pause_event.set()  # 解除暂停以便退出
```

#### 4.2.2 线程安全保证

| 资源类型 | 保护机制 | 说明 |
|----------|----------|------|
| `_task_queue` | Queue 内部锁 | Python queue.Queue 本身线程安全 |
| `_cancel_event` | threading.Event | 原子操作，无需额外锁 |
| `_current_task` | threading.Lock | 读写都需要获取锁 |
| TrackingCore | 由实现类保证 | 接口文档要求线程安全 |

### 4.3 MainWindow

#### 4.3.1 类结构

```python
class MainWindow(QMainWindow):
    """
    主窗口 - 应用程序的顶层容器
    
    职责：
    1. 组装所有子组件
    2. 连接信号槽
    3. 协调全局状态
    4. 处理窗口级别的事件（关闭、缩放等）
    """
    
    def __init__(self, tracking_core: TrackingCoreInterface = None):
        super().__init__()
        
        # 注入算法实例（如果没有则使用空实现）
        self._tracking_core = tracking_core or DummyTrackingCore()
        
        # 子组件（稍后初始化）
        self._splitter = None
        self._left_widget = None       # Open3DWidget
        self._right_widget = None      # Open3DWidget
        self._control_panel = None     # ControlPanel
        self._status_bar = None
        self._worker = None            # WorkerThread
        self._controller = None        # PlaybackController
        
        # 初始化 UI
        self._setup_ui()
        self._connect_signals()
        self._initialize_worker()
        self._apply_style()
    
    def _setup_ui(self):
        """构建 UI 布局"""
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # 水平分割器（左右布局）
        self._splitter = QSplitter(Qt.Horizontal)
        
        # ===== 左侧面板 =====
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 5, 5, 5)
        
        # 左侧 3D 视图
        self._left_widget = Open3DWidget()
        self._left_widget.setObjectName("leftViewer")
        left_layout.addWidget(self._left_widget, stretch=7)
        
        # 控制面板
        self._control_panel = ControlPanel()
        left_layout.addWidget(self._control_panel, stretch=3)
        
        # ===== 右侧面板 =====
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(5, 5, 5, 5)
        
        self._right_widget = Open3DWidget()
        self._right_widget.setObjectName("rightViewer")
        right_layout.addWidget(self._right_widget)
        
        # 组装
        self._splitter.addWidget(left_panel)
        self._splitter.addWidget(right_panel)
        self._splitter.setSizes([600, 600])  # 初始比例 1:1
        
        main_layout.addWidget(self._splitter)
        
        # 状态栏
        self._status_bar = self.statusBar()
        self._status_bar.showMessage("Ready")
    
    def _connect_signals(self):
        """连接所有信号槽"""
        # 控制面板信号
        self._control_panel.signal_dir_selected.connect(self._on_dir_selected)
        self._control_panel.signal_frame_changed.connect(self._on_frame_changed)
        self._control_panel.signal_play_clicked.connect(self._on_play_clicked)
        self._control_panel.signal_mode_changed.connect(self._on_mode_changed)
        self._control_panel.signal_accumulate_toggled.connect(
            self._on_accumulate_toggled
        )
        
        # 工作线程信号
        self._worker.signals.result_ready.connect(self._on_result_ready)
        self._worker.signals.error_occurred.connect(self._on_error)
        self._worker.signals.status_changed.connect(self._update_status)
```

#### 4.3.2 关键槽函数

```python
    def _on_result_ready(self, result: TaskResult):
        """
        处理工作线程返回的结果 ⭐ 核心函数
        
        此函数在主线程中执行，负责：
        1. 更新左侧视图（原始点云）
        2. 更新右侧视图（跟踪结果）
        3. 更新 UI 状态（进度条、标签、状态栏）
        4. 如果正在播放，自动触发下一帧
        """
        if not result.success:
            self._show_error(f"Frame {result.frame_id}: {result.error_message}")
            self._stop_playback()
            return
        
        if result.cancelled:
            self._update_status("Task cancelled")
            return
        
        # 获取控制器状态
        should_accumulate = self._controller.accumulate_enabled
        current_mode = self._controller.mode
        
        # ===== 更新左侧视图 =====
        if should_accumulate and not self._controller.is_seeking_backward:
            # 累积模式：追加新几何体
            self._left_widget.add_point_cloud(
                name=f"frame_{result.frame_id}",
                points=result.frame_data.points,
                colors=self._config['left_cloud_color']
            )
        else:
            # 非累积模式：替换几何体
            self._left_widget.clear_all_geometries()
            self._left_widget.add_point_cloud(
                name="current_frame",
                points=result.frame_data.points,
                colors=self._config['left_cloud_color']
            )
        
        # ===== 更新右侧视图 =====
        if current_mode == 'play' and result.tracking_result:
            self._update_right_view(result.tracking_result, result.frame_id, 
                                   should_accumulate)
        elif current_mode == 'preview':
            # 预览模式：右侧可选择显示原始点云或留空
            if self._config['preview_show_original']:
                self._right_widget.clear_all_geometries()
                self._right_widget.add_point_cloud(
                    name="preview",
                    points=result.frame_data.points,
                    colors=self._config['left_cloud_color']
                )
            else:
                self._right_widget.clear_all_geometries()
        
        # ===== 更新状态 =====
        self._control_panel.update_frame_display(result.frame_id)
        self._status_bar.showMessage(
            f"Frame {result.frame_id} | "
            f"Time: {result.total_elapsed_ms:.1f}ms | "
            f"Mode: {current_mode.upper()}"
        )
        
        # ===== 自动播放下一帧 =====
        if self._controller.is_playing:
            next_frame = result.frame_id + 1
            if next_frame < self._controller.total_frames:
                self._enqueue_frame_task(next_frame)
            else:
                # 播放结束
                self._stop_playback()
                self._status_bar.showMessage("Playback completed")
    
    def _update_right_view(self, tracking_result: TrackingResult, 
                          frame_id: int, accumulate: bool):
        """更新右侧跟踪结果视图"""
        if not accumulate or self._controller.is_seeking_backward:
            self._right_widget.clear_all_geometries()
        
        for obj in tracking_result.objects:
            color = self._get_color_for_uid(obj.uid)
            
            # 显示目标点云
            self._right_widget.add_point_cloud(
                name=f"obj_{obj.uid}_f{frame_id}",
                points=obj.points,
                colors=[color] * len(obj.points),
                point_size=self._config['tracked_point_size']
            )
            
            # 显示 UID 标签（可选）
            if self._config['show_uid_labels']:
                self._right_widget.add_text_3d(
                    name=f"label_{obj.uid}",
                    text=str(obj.uid),
                    position=obj.center
                )
            
            # 累积模式下绘制轨迹线（如果有历史位置）
            if accumulate:
                self._draw_trajectory(obj.uid, obj.center)
```

### 4.4 PlaybackController

```python
class PlaybackState(Enum):
    IDLE = "idle"           # 空闲
    PLAYING = "playing"     # 播放中
    PAUSED = "paused"       # 已暂停
    SEEKING = "seeking"     # 正在跳转


class PlaybackController:
    """
    播放控制器 - 管理播放状态和帧序列
    
    设计为纯逻辑类（不继承 Qt 类），便于测试和维护
    """
    
    def __init__(self):
        # 状态
        self._state = PlaybackState.IDLE
        self._current_frame = 0
        self._total_frames = 0
        self._file_list = []  # 排序后的文件路径列表
        
        # 设置
        self.mode = 'preview'  # 'preview' or 'play'
        self.accumulate_enabled = False
        self.is_seeking_backward = False
        
        # 回调（由 MainWindow 设置）
        self.on_frame_request = None  # callable(frame_id)
        on_state_changed = None      # callable(state)
    
    # ========== 目录管理 ==========
    
    def load_directory(self, dir_path: str) -> bool:
        """
        加载点云文件目录
        
        流程：
        1. 扫描目录下所有 .pcd 文件
        2. 使用 natsort 自然排序
        3. 计算全局包围盒
        4. 重置播放状态
        """
        import os
        from natsort import natsorted
        
        if not os.path.isdir(dir_path):
            return False
        
        # 扫描文件
        files = [
            os.path.join(dir_path, f) 
            for f in os.listdir(dir_path) 
            if f.lower().endswith('.pcd')
        ]
        
        if not files:
            return False
        
        # 自然排序
        self._file_list = natsorted(files)
        self._total_frames = len(self._file_list)
        
        # 重置状态
        self.reset()
        
        return True
    
    def get_file_path(self, frame_id: int) -> str:
        """获取指定帧的文件路径"""
        if 0 <= frame_id < self._total_frames:
            return self._file_list[frame_id]
        return ""
    
    # ========== 播放控制 ==========
    
    def start_playback(self):
        """开始播放"""
        self._state = PlaybackState.PLAYING
        self._notify_state_change()
    
    def pause_playback(self):
        """暂停播放"""
        self._state = PlaybackState.PAUSED
        self._notify_state_change()
    
    def stop_playback(self):
        """停止播放"""
        self._state = PlaybackState.IDLE
        self._notify_state_change()
    
    def seek_to(self, frame_id: int):
        """
        跳转到指定帧
        
        特殊处理：
        - 向后跳转时标记 is_seeking_backward=True
        - 如果启用累积模式，触发重建累积逻辑
        """
        old_frame = self._current_frame
        
        self._current_frame = max(0, min(frame_id, self._total_frames - 1))
        self._state = PlaybackState.SEEKING
        
        # 检测向后跳转
        if self._current_frame < old_frame:
            self.is_seeking_backward = True
            # TODO: 触发累积几何体重建
        else:
            self.is_seeking_backward = False
        
        self._notify_state_change()
    
    def advance_frame(self) -> bool:
        """前进到下一帧，返回是否成功"""
        if self._current_frame < self._total_frames - 1:
            self._current_frame += 1
            return True
        return False
    
    def reset(self):
        """重置所有状态"""
        self._current_frame = 0
        self._state = PlaybackState.IDLE
        self.is_seeking_backward = False
    
    # ========== 属性访问 ==========
    
    @property
    def state(self) -> PlaybackState:
        return self._state
    
    @property
    def is_playing(self) -> bool:
        return self._state == PlaybackState.PLAYING
    
    @property
    def current_frame(self) -> int:
        return self._current_frame
    
    @property
    def total_frames(self) -> int:
        return self._total_frames
    
    def _notify_state_change(self):
        if self.on_state_changed:
            self.on_state_changed(self._state)
```

---

## 5. 关键机制设计

### 5.1 生产者-消费者队列

#### 5.1.1 架构图

```
Producer (Main Thread)          Consumer (Worker Thread)
        │                              │
        │  Task(frame_id=0)            │
        ├──────────────queue───────────▶│
        │                              │ execute(task)
        │  Task(frame_id=1)            │
        ├───────[queued]               │
        │                              │ result_ready ◄──┐
        │  Task(frame_id=2)            │                 │
        ├───────[queued]               │                 │
        │                              │                 │
        │                              ├─signal─────────┘
        │                              │
        │                     (process next task)
```

#### 5.1.2 队列容量控制

```python
class BoundedTaskQueue:
    """
    有界任务队列 - 防止内存溢出
    
    设计决策：
    - 最大容量 100 个任务
    - 当队列满时，丢弃最旧的任务（或拒绝新任务）
    - 提供背压（backpressure）机制
    """
    MAX_SIZE = 100
    
    def __init__(self):
        self._queue = Queue(maxsize=self.MAX_SIZE)
        self._dropped_count = 0
    
    def put(self, task: Task, strategy: str = 'block') -> bool:
        """
        添加任务
        
        Args:
            task: 任务对象
            strategy: 'block' | 'drop_oldest' | 'reject'
            
        Returns:
            是否成功入队
        """
        if strategy == 'block':
            try:
                self._queue.put(task, timeout=1.0)  # 最多等 1 秒
                return True
            except Full:
                return False
        
        elif strategy == 'drop_oldest':
            # 丢弃最旧的，加入新的
            try:
                self._queue.get_nowait()
            except Empty:
                pass
            self._queue.put(task)
            return True
        
        elif strategy == 'reject':
            # 队列满时拒绝
            if self._queue.full():
                self._dropped_count += 1
                return False
            self._queue.put(task)
            return True
```

### 5.2 图像残留（轨迹累积）机制

#### 5.2.1 功能描述

图像残留允许用户在播放过程中**保留历史帧的点云**，形成轨迹累积效果。

#### 5.2.2 实现策略

**策略选择：**

| 策略 | 适用场景 | 优点 | 缺点 |
|------|----------|------|------|
| **A: 完全累积** | 帧数 < 200 | 实现简单 | 内存线性增长 |
| **B: 滑动窗口** | 帧数 200-1000 | 内存可控 | 丢失早期轨迹 |
| **C: 稀疏采样** | 帧数 > 1000 | 内存恒定 | 轨迹不连续 |
| **D: LOD 分层** | 通用方案 | 平衡性能与效果 | 实现复杂 |

**推荐：混合策略（B + D）**

```python
class AccumulationManager:
    """
    累积管理器 - 控制残留模式的几何体管理
    """
    
    def __init__(self, config: dict):
        self._max_frames = config.get('max_accumulated_frames', 300)
        self._downsample_threshold = config.get('downsample_threshold', 100)
        self._merge_distance = config.get('merge_distance', 0.5)
        
        # 存储历史帧数据（轻量级：只有点和颜色，不含 O3D 对象）
        self._history: Dict[int, FrameCache] = {}
        self._frame_order = []  # 维护帧顺序
    
    def add_frame(self, frame_id: int, points: np.ndarray, 
                  colors: np.ndarray):
        """添加新帧到累积缓冲区"""
        # 如果超过上限，移除最老的帧
        if len(self._history) >= self._max_frames:
            oldest_id = self._frame_order.pop(0)
            del self._history[oldest_id]
        
        # 存储数据
        self._history[frame_id] = FrameCache(
            points=points.copy(),  # 拷贝一份，避免引用问题
            colors=colors.copy() if colors is not None else None
        )
        self._frame_order.append(frame_id)
    
    def get_accumulated_geometries(self) -> List[o3d.geometry.Geometry]:
        """
        获取所有累积的几何体（用于渲染）
        
        Optimization:
        - 旧帧降采样
        - 相邻帧合并（如果距离很近）
        """
        geometries = []
        
        for i, frame_id in enumerate(self._frame_order):
            cache = self._history[frame_id]
            
            # 旧帧降采样
            age = len(self._frame_order) - i
            if age > self._downsample_threshold:
                pcd = o3d.geometry.PointCloud()
                pcd.points = o3d.utility.Vector3dVector(cache.points)
                pcd = pcd.voxel_down_sample(voxel_size=age * 0.01)
                geometries.append(pcd)
            else:
                pcd = o3d.geometry.PointCloud()
                pcd.points = o3d.utility.Vector3dVector(cache.points)
                if cache.colors is not None:
                    pcd.colors = o3d.utility.Vector3dVector(cache.colors)
                geometries.append(pcd)
        
        return geometries
    
    def clear(self):
        """清空所有累积数据"""
        self._history.clear()
        self._frame_order.clear()
    
    def rebuild_up_to(self, target_frame: int, 
                      loader_func) -> None:
        """
        重建累积到指定帧（用于向后跳转）
        
        Args:
            loader_func: callable(frame_id) -> (points, colors)
        """
        self.clear()
        
        for fid in range(target_frame + 1):
            points, colors = loader_func(fid)
            self.add_frame(fid, points, colors)


@dataclass
class FrameCache:
    """单帧缓存数据（轻量级）"""
    points: np.ndarray
    colors: Optional[np.ndarray] = None
```

#### 5.2.3 回退跳转处理流程

```
用户拖动进度条从 frame_100 到 frame_30
              │
              ▼
    ┌─────────────────────┐
    │ 检测到 backward_seek │
    └──────────┬──────────┘
               │
               ▼
    ┌─────────────────────┐
    │ Option A: 快速方案    │
    │ - 弹窗提示用户        │
    │ - 自动关闭残留模式    │
    │ - 仅显示当前帧        │
    └─────────────────────┘
               │
               ▼ (或者)
    ┌─────────────────────┐
    │ Option B: 完整方案    │
    │ - 清空累积缓冲区      │
    │ - 从 frame_0 顺序     │
    │   重新加载到 frame_30 │
    │ - 显示加载进度        │
    │ - 恢复正常播放        │
    └─────────────────────┘
```

**推荐默认行为**：Option A（用户体验更好），但在配置文件中提供开关允许使用 Option B。

### 5.3 同步显示与帧同步

#### 5.3.1 同步要求

| 要求 | 实现方式 | 保证程度 |
|------|----------|----------|
| 左右窗口同时更新 | 在同一个槽函数中顺序更新 | 强一致 |
| 播放不丢帧 | 串行等待上一帧完成 | 强一致 |
| UI 不卡顿 | 工作线程执行算法 | 最佳 effort |
| 进度条与实际帧一致 | 收到结果后才移动进度条 | 强一致 |

#### 5.3.2 帧同步协议

```python
class FrameSynchronizer:
    """
    帧同步器 - 确保帧的顺序执行
    
    State Machine:
    
    IDLE ──▶ REQUESTED ──▶ PROCESSING ──▶ COMPLETED ──▶ IDLE
     ▲                                                        │
     └────────────────────────────────────────────────────────┘
                                                              (next frame)
    """
    
    def __init__(self):
        self._expected_frame = -1
        self._lock = threading.Lock()
        self._frame_completed = threading.Event()
    
    def request_frame(self, frame_id: int) -> bool:
        """
        请求处理新帧
        
        只有上一个帧完成后才能请求下一个
        """
        with self._lock:
            if self._expected_frame == -1 or self._frame_completed.is_set():
                self._expected_frame = frame_id
                self._frame_completed.clear()
                return True
            return False  # 上一个帧还没完成
    
    def mark_completed(self, frame_id: int):
        """标记帧已完成"""
        with self._lock:
            if frame_id == self._expected_frame:
                self._frame_completed.set()
    
    def wait_for_completion(self, timeout: float = 10.0) -> bool:
        """等待当前帧完成"""
        return self._frame_completed.wait(timeout=timeout)
```

### 5.4 任务取消与恢复机制

#### 5.4.1 取消层级

```
Level 1: 软取消 (Graceful Cancel)
├── 设置 cancel_event 标志位
├── 工作线程在安全点检查标志
├── 当前任务正常退出，返回 cancelled=True
└── 队列中剩余任务被丢弃
    │
    ▼
Level 2: 硬取消 (Force Cancel) [紧急情况使用]
├── 清空队列
├── 工作线程立即终止（不推荐，可能导致资源泄漏）
└── 重建工作线程
```

#### 5.4.2 取消流程详解

```python
def cancel_and_reset(self):
    """
    完整的取消和重置流程
    
    Timeline:
    T=0ms:  用户点击取消/新操作
    T=0ms:  调用 worker.cancel_all()
    T=0ms:  禁用播放按钮（防止重复点击）
    T=0-5ms: 清空队列中的待处理任务
    T=5-??:  工作线程检测到取消标志，中止当前任务
    T=??:   收到 cancelled 结果信号
    T=??:   更新 UI 为空闲状态，启用按钮
    """
    # 1. 立即停止播放状态
    self._controller.stop_playback()
    
    # 2. 请求工作线程取消
    self._worker.cancel_all()
    
    # 3. 更新 UI 状态（禁用敏感控件）
    self._control_panel.set_busy(True)
    self._update_status("Cancelling...")
    
    # 4. （异步）工作线程完成后会发送 result_ready 信号
    # 在 _on_result_ready 中检测 cancelled 标志，
    # 然后恢复 UI 状态
```

---

## 6. 交互逻辑规范

### 6.1 播放流程

```
┌─────────────────────────────────────────────────────┐
│                    播放状态机                          │
│                                                     │
│  ┌──────┐   play   ┌─────────┐  complete   ┌──────┐│
│  │ IDLE │────────▶│ PLAYING │──────────▶ │ IDLE ││
│  └▲────┘          └────┬────┘            └──────┘│
│    │ pause              │ pause                   │
│    └────────────────────┘                         │
│                                                     │
│  Transitions:                                       │
│  - IDLE → PLAYING: 点击播放按钮                      │
│  - PLAYING → PAUSED: 点击暂停按钮                    │
│  - PAUSED → PLAYING: 点击播放按钮（继续）             │
│  - PLAYING/PUSED → IDLE: 播放完/停止/错误/跳转      │
└─────────────────────────────────────────────────────┘
```

**详细步骤：**

1. **用户点击播放**
   - 验证：目录已加载？当前不是播放中？
   - 状态转换：IDLE/PAUSED → PLAYING
   - 如果在最后一帧：重置到第一帧
   - 发送当前帧任务到工作线程

2. **收到帧结果** (`_on_result_ready`)
   - 更新左右视图（见 4.3.2）
   - 移动进度条到当前帧
   - 检查：仍在播放状态？
     - Yes: `current_frame++`，发送下一帧任务
     - No: 什么都不做（可能是用户暂停了）

3. **播放结束条件**
   - `current_frame == total_frames - 1` 且收到最后一帧结果
   - 转换到 IDLE 状态
   - 可选：自动循环（如果设置了 loop 模式）

### 6.2 进度条拖拽

```python
def _on_frame_changed(self, frame_id: int):
    """
    进度条值改变时的处理（用户拖拽或点击）
    """
    # 1. 验证 frame_id 有效范围
    frame_id = max(0, min(frame_id, self._controller.total_frames - 1))
    
    # 2. 如果正在播放，先停止
    was_playing = self._controller.is_playing
    if was_playing:
        self._stop_playback()
    
    # 3. 取消所有待处理任务
    self._worker.cancel_all()
    
    # 4. 检测是否向后跳转
    if frame_id < self._controller.current_frame:
        self._handle_backward_seek(frame_id)
    else:
        self._controller.is_seeking_backward = False
    
    # 5. 更新控制器状态
    self._controller.seek_to(frame_id)
    
    # 6. 立即发送新帧任务（高优先级）
    task = Task(
        frame_id=frame_id,
        file_path=self._controller.get_file_path(frame_id),
        mode=self._controller.mode,
        timestamp=frame_id * 0.05,  # 假设 20fps
        priority=10  # 高优先级
    )
    
    if not self._worker.enqueue_task(task):
        self._show_error("Failed to enqueue task")
    
    # 7. 如果之前在播放，播放完成后自动继续
    # （可选：取决于产品需求）

def _handle_backward_seek(self, target_frame: int):
    """处理向后跳转的特殊逻辑"""
    if self._controller.accumulate_enabled:
        reply = QMessageBox.question(
            self,
            "Backward Seek",
            "Accumulation mode will be disabled when seeking backward.\n"
            "Do you want to continue?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        
        if reply == QMessageBox.Yes:
            # 关闭累积模式
            self._control_panel.set_accumulate(False)
            self._controller.accumulate_enabled = False
        else:
            # 取消跳转，恢复原位置
            self._control_panel.set_frame_position(
                self._controller.current_frame
            )
            return
    
    self._controller.is_seeking_backward = True
```

### 6.3 模式切换

```python
def _on_mode_changed(self, new_mode: str):
    """
    预览/播放模式切换
    """
    # 1. 如果正在处理任务，先取消
    if self._worker.is_processing:
        self._worker.cancel_all()
        # 等待当前任务完成或取消（最多等待 2 秒）
        QThread.msleep(200)
    
    # 2. 更新模式
    self._controller.mode = new_mode
    
    # 3. 清空两侧视图
    self._left_widget.clear_all_geometries()
    self._right_widget.clear_all_geometries()
    
    # 4. 重置算法状态（如果是切换到播放模式）
    if new_mode == 'play':
        self._tracking_core.reset()
    
    # 5. 重新显示当前帧
    current = self._controller.current_frame
    if current >= 0:
        self._enqueue_frame_task(current)
    
    # 6. 更新 UI 提示
    mode_text = "Preview" if new_mode == 'preview' else "Tracking"
    self._update_status(f"Mode changed to: {mode_text}")
```

### 6.4 目录切换

```python
def _on_dir_selected(self, dir_path: str):
    """
    选择新目录
    """
    # 1. 停止一切
    self._stop_playback()
    self._worker.cancel_all()
    
    # 2. 等待工作线程空闲（最多 1 秒）
    deadline = time.time() + 1.0
    while self._worker.is_processing and time.time() < deadline:
        QThread.msleep(50)
        QApplication.processEvents()
    
    # 3. 加载新目录
    if not self._controller.load_directory(dir_path):
        self._show_error(f"Failed to load directory: {dir_path}")
        return
    
    # 4. 清空所有显示
    self._left_widget.clear_all_geometries()
    self._right_widget.clear_all_geometries()
    self._accumulation_manager.clear()
    
    # 5. 重置算法
    self._tracking_core.reset()
    
    # 6. 计算全局包围盒并设置视口
    bbox = self._calculate_global_bbox(dir_path)
    self._left_widget.set_view_bounds(bbox)
    self._right_widget.set_view_bounds(bbox)
    
    # 7. 更新控件
    self._control_panel.set_frame_range(0, 
                                        self._controller.total_frames - 1)
    self._control_panel.set_frame_position(0)
    
    # 8. 更新状态栏
    self._status_bar.showMessage(
        f"Loaded {self._controller.total_frames} frames from: {dir_path}"
    )

def _calculate_global_bbox(self, dir_path: str) -> tuple:
    """
    计算所有 PCD 文件的全局包围盒
    
    Optimization: 可以采样计算（例如每 10 帧采一次）以提高速度
    """
    import glob
    
    files = sorted(glob.glob(os.path.join(dir_path, "*.pcd")))
    
    all_points = []
    
    # 采样策略：最多读取 100 个文件来估计包围盒
    sample_step = max(1, len(files) // 100)
    
    for i in range(0, len(files), sample_step):
        try:
            pcd = o3d.io.read_point_cloud(files[i])
            points = np.asarray(pcd.points)
            all_points.append(points)
        except:
            continue
    
    if not all_points:
        # 默认包围盒
        return (-10, 10, -10, 10, 0, 20)
    
    all_points = np.vstack(all_points)
    
    xmin, ymin, zmin = all_points.min(axis=0)
    xmax, ymax, zmax = all_points.max(axis=0)
    
    # 扩展 10% 边距
    margin_x = (xmax - xmin) * 0.1
    margin_y = (ymax - ymin) * 0.1
    margin_z = (zmax - zmin) * 0.1
    
    return (
        xmin - margin_x, xmax + margin_x,
        ymin - margin_y, ymax + margin_y,
        zmin - margin_z, zmax + margin_z
    )
```

---

## 7. UI 视觉规范

### 7.1 布局结构

```
┌─────────────────────────────────────────────────────────────────┐
│  MainWindow (QMainWindow)                                       │
│  ┌─────────────────────────────────┬───────────────────────────┐│
│  │         Left Panel              │      Right Panel          ││
│  │  ┌───────────────────────────┐  │  ┌─────────────────────┐  ││
│  │  │                           │  │  │                     │  ││
│  │  │     Open3DWidget           │  │  │   Open3DWidget      │  ││
│  │  │     (原始点云)              │  │  │   (跟踪结果)         │  ││
│  │  │                           │  │  │                     │  ││
│  │  │                           │  │  │                     │  ││
│  │  └───────────────────────────┘  │  └─────────────────────┘  ││
│  │  ┌───────────────────────────┐  │                           ││
│  │  │     ControlPanel           │  │                           ││
│  │  │  ┌─────────────────────┐  │  │                           ││
│  │  │  │ [📁 Select Dir]     │  │  │                           ││
│  │  │  └─────────────────────┘  │  │                           ││
│  │  │  ┌─────────────────────┐  │  │                           ││
│  │  │  │ ▶━━━━━━━━●━━━━━━━━━▶│  │  │                           ││
│  │  │  └─────────────────────┘  │  │                           ││
│  │  │  [▶ Play] [⏹ Pause]      │  │                           ││
│  │  │  ☐ Accumulate Trails      │  │                           ││
│  │  │  ● Preview  ○ Tracking    │  │                           ││
│  │  │  Frame: 0 / 100           │  │                           ││
│  │  └───────────────────────────┘  │                           ││
│  └─────────────────────────────────┴───────────────────────────┘│
│  Status: Ready | Mode: Preview | FPS: --                        │
└─────────────────────────────────────────────────────────────────┘
```

### 7.2 视口配置

```python
DEFAULT_VIEW_CONFIG = {
    # 背景
    'background_color': (1.0, 1.0, 1.0),  # 白色背景
    
    # 坐标系
    'show_coordinate_system': True,
    'coordinate_system_size': 1.0,
    
    # 网格地面
    'show_ground_grid': True,
    'ground_grid_color': (0.8, 0.8, 0.8, 0.5),  # 灰色半透明
    'ground_grid_size': 50.0,  # 50m x 50m
    'ground_grid_divisions': 20,
    
    # 默认视角
    'default_view': {
        'front': [0, 0, -1],      # 视线方向
        'look_at': [0, 0, 5],      # 焦点
        'up': [0, 0, 1],          # 上方向 (Z轴向上)
        'field_of_view': 60.0,     # 视角
        'zoom': 1.0,
    },
    
    # 点云渲染
    'point_size': 2.0,
    'left_cloud_color': (0.1, 0.1, 0.1),  # 近似黑色
}

# 右侧跟踪结果显示配置
TRACKING_VIEW_CONFIG = {
    'show_uid_labels': True,
    'uid_label_font_size': 16,
    'tracked_point_size': 3.0,
    'show_trajectory_lines': True,
    'trajectory_line_width': 2.0,
    # UID 颜色映射（从 HSV 色环均匀采样）
    'color_map': 'hsv',
}
```

### 7.3 点云样式

#### 7.3.1 原始点云（左侧）

| 属性 | 值 | 说明 |
|------|-----|------|
| 颜色 | 黑色 `(0.1, 0.1, 0.1)` | 或高度灰度映射 |
| 点大小 | 2.0 px | 可通过 UI 调节 |
| 形状 | 圆形 | Open3D 默认 |

**高度灰度映射（可选增强）：**

```python
def height_to_grayscale(points: np.ndarray, 
                        z_range: tuple) -> np.ndarray:
    """
    将 Z 坐标映射为灰度颜色
    
    Args:
        points: (N, 3) 点云
        z_range: (z_min, z_max)
    """
    z = points[:, 2]
    normalized = (z - z_range[0]) / (z_range[1] - z_range[0])
    normalized = np.clip(normalized, 0, 1)
    
    # 生成灰度颜色 (N, 3)
    colors = np.tile(normalized.reshape(-1, 1), (1, 3))
    return colors
```

#### 7.3.2 跟踪结果（右侧）

| 属性 | 值 | 说明 |
|------|-----|------|
| 颜色 | 按 UID 分配 | HSV 均匀采样 |
| 点大小 | 3.0 px | 比原始点大 |
| 标签 | UID 数字 | 在目标中心上方 |

**UID 颜色分配算法：**

```python
def get_uid_color(uid: int, total_uids: int = 100) -> tuple:
    """
    为 UID 分配唯一颜色（HSV 色环均匀采样）
    
    保证：
    1. 相邻 UID 颜色差异明显
    2. 总 UID 数量变化时颜色保持稳定
    3. 前 10 种颜色为高区分度预定义色
    """
    # 高频使用的预定义颜色（易区分）
    predefined_colors = [
        (1.0, 0.0, 0.0),    # 红
        (0.0, 0.5, 0.0),    # 绿
        (0.0, 0.0, 1.0),    # 蓝
        (1.0, 1.0, 0.0),    # 黄
        (1.0, 0.0, 1.0),    # 品红
        (0.0, 1.0, 1.0),    # 青
        (1.0, 0.5, 0.0),    # 橙
        (0.5, 0.0, 0.5),    # 紫
        (0.0, 0.5, 0.5),    # 深青
        (0.5, 0.5, 0.0),    # 橄榄
    ]
    
    if uid < len(predefined_colors):
        return predefined_colors[uid]
    
    # 使用黄金角度分布（更均匀）
    golden_angle = 137.508 * np.pi / 180
    hue = ((uid - len(predefined_colors)) * golden_angle) % 1.0
    
    # HSV to RGB (saturation=0.85, value=0.95)
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 0.95)
    return (r, g, b)
```

### 7.4 样式表 (QSS) 规范

```qss
/* ===== 全局样式 ===== */
QWidget {
    font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
    color: #333333;
}

/* ===== 主窗口 ===== */
QMainWindow {
    background-color: #F5F5F5;
}

/* ===== 分割器 ===== */
QSplitter::handle {
    background-color: #E0E0E0;
    width: 2px;
    border-radius: 1px;
}

QSplitter::handle:hover {
    background-color: #BBBBBB;
}

/* ===== 3D 视图容器 ===== */
#leftViewer, #rightViewer {
    background-color: #FFFFFF;
    border: 1px solid #DDDDDD;
    border-radius: 4px;
}

/* ===== 控制面板 ===== */
ControlPanel {
    background-color: #FAFAFA;
    border: 1px solid #E0E0E0;
    border-radius: 6px;
    padding: 12px;
}

/* ===== 按钮 ===== */
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #CCCCCC;
    border-radius: 4px;
    padding: 8px 16px;
    min-width: 80px;
    min-height: 28px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #F0F0F0;
    border-color: #AAAAAA;
}

QPushButton:pressed {
    background-color: #E8E8E8;
}

QPushButton:checked {
    background-color: #E3F2FD;
    border-color: #2196F3;
    color: #1976D2;
}

QPushButton:disabled {
    background-color: #F5F5F5;
    color: #AAAAAA;
}

/* 主要操作按钮（蓝色强调）*/
QPushButton#btnPrimary {
    background-color: #2196F3;
    color: white;
    border: none;
}

QPushButton#btnPrimary:hover {
    background-color: #1976D2;
}

QPushButton#btnPrimary:pressed {
    background-color: #1565C0;
}

/* ===== 滑块（进度条）===== */
QSlider::groove:horizontal {
    border: none;
    height: 6px;
    background-color: #E0E0E0;
    border-radius: 3px;
}

QSlider::sub-page:horizontal {
    background-color: #2196F3;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background-color: #FFFFFF;
    border: 2px solid #2196F3;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
}

QSlider::handle:horizontal:hover {
    background-color: #E3F2FD;
}

/* ===== 复选框 ===== */
QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 3px;
    border: 2px solid #CCCCCC;
    background-color: white;
}

QCheckBox::indicator:checked {
    background-color: #2196F3;
    border-color: #2196F3;
    image: url(data:image/svg+xml;base64,...); /* checkmark */
}

/* ===== 单选按钮 ===== */
QRadioButton {
    spacing: 8px;
}

QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 9px;
    border: 2px solid #CCCCCC;
    background-color: white;
}

QRadioButton::indicator:checked {
    border-color: #2196F3;
    background-color: white;
}

QRadioButton::indicator:checked::after {
    /* 内部圆点 */
    width: 8px;
    height: 8px;
    border-radius: 4px;
    background-color: #2196F3;
}

/* ===== 标签 ===== */
QLabel#lblFrameCount {
    font-size: 14px;
    font-weight: bold;
    color: #1976D2;
}

QLabel#lblStatus {
    font-size: 12px;
    color: #666666;
}

/* ===== 状态栏 ===== */
QStatusBar {
    background-color: #FAFAFA;
    border-top: 1px solid #E0E0E0;
    padding: 4px;
    font-size: 12px;
}

QStatusBar QLabel {
    padding: 0 10px;
}

/* ===== 信息/警告/错误提示 ===== */
.info-message {
    color: #1976D2;
    background-color: #E3F2FD;
    padding: 8px;
    border-radius: 4px;
}

.warning-message {
    color: #F57C00;
    background-color: #FFF3E0;
    padding: 8px;
    border-radius: 4px;
}

.error-message {
    color: #D32F2F;
    background-color: #FFEBEE;
    padding: 8px;
    border-radius: 4px;
}
```

---

## 8. 性能优化策略

### 8.1 性能指标目标

| 指标 | 目标值 | 测试方法 |
|------|--------|----------|
| UI 响应时间 | < 100ms | 按钮点击到视觉反馈 |
| 帧加载时间 | < 50ms/万点 | 读取 PCD 文件 |
| 算法处理时间 | < 200ms/frame | 取决于具体算法 |
| 视图刷新率 | ≥ 24 FPS | Open3D 渲染帧率 |
| 内存占用 | < 2GB (1000帧) | Windows 任务管理器 |

### 8.2 优化清单

| 编号 | 优化项 | 优先级 | 实现难度 | 预期收益 |
|------|--------|--------|----------|----------|
| P01 | **PCD 文件缓存** | P0 | 低 | 避免 I/O 重复 |
| P02 | **增量几何体更新** | P0 | 中 | 减少 GPU 开销 |
| P03 | **点云降采样（大场景）** | P1 | 低 | 显著降低显存 |
| P04 | **几何体批处理** | P1 | 中 | 减少 Draw Call |
| P05 | **延迟加载（懒加载）** | P1 | 中 | 减少启动时间 |
| P06 | **LOD（多细节层次）** | P2 | 高 | 远近物体差异化 |
| P07 | **GPU 加速点云处理** | P2 | 高 | 适合超大规模数据 |

### 8.3 PCD 文件缓存机制

```python
class PointCloudCache:
    """
    PCD 文件缓存 - 避免重复磁盘 I/O
    
    Strategy: LRU (Least Recently Used)
    """
    
    def __init__(self, max_size_mb: int = 500):
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()
        self._max_size_bytes = max_size_mb * 1024 * 1024
        self._current_size_bytes = 0
    
    def get(self, frame_id: int, loader_func, file_path: str) -> np.ndarray:
        """
        获取点云数据（命中缓存则直接返回）
        
        Args:
            loader_func: callable(file_path) -> np.ndarray
        """
        if frame_id in self._cache:
            # 命中：移到末尾（最近使用）
            self._cache.move_to_end(frame_id)
            return self._cache[frame_id]
        
        # 未命中：加载
        points = loader_func(file_path)
        size_bytes = points.nbytes
        
        # 淘汰旧数据直到有足够空间
        while (self._current_size_bytes + size_bytes > self._max_size_bytes 
               and self._cache):
            oldest_id, oldest_data = self._cache.popitem(last=False)
            self._current_size_bytes -= oldest_data.nbytes
        
        # 存入缓存
        self._cache[frame_id] = points
        self._current_size_bytes += size_bytes
        
        return points
    
    def invalidate(self, frame_id: int = None):
        """使缓存失效"""
        if frame_id is not None:
            if frame_id in self._cache:
                self._current_size_bytes -= self._cache[frame_id].nbytes
                del self._cache[frame_id]
        else:
            self._cache.clear()
            self._current_size_bytes = 0
    
    def prefetch(self, frame_ids: List[int], loader_func, 
                 file_list: List[str]):
        """预加载指定帧（后台线程）"""
        def _prefetch_worker():
            for fid in frame_ids:
                if fid not in self._cache:
                    self.get(fid, loader_func, file_list[fid])
        
        thread = Thread(target=_prefetch_worker, daemon=True)
        thread.start()
```

### 8.4 大规模点云优化

```python
def optimize_large_point_cloud(points: np.ndarray, 
                               target_size: int = 50000) -> np.ndarray:
    """
    优化大规模点云（降采样 + 简化）
    
    Args:
        points: 原始点云 (N, 3)
        target_size: 目标点数
        
    Returns:
        优化后的点云
    """
    if len(points) <= target_size:
        return points
    
    # 方法1: 体素降采样
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)
    
    # 根据点数量自适应计算 voxel_size
    voxel_size = (len(points) / target_size) ** (1/3) * 0.01
    pcd_down = pcd.voxel_down_sample(voxel_size=voxel_size)
    
    return np.asarray(pcd_down.points)
```

---

## 9. 错误处理与日志

### 9.1 错误分类

| 类型 | 示例 | 处理方式 | 用户提示 |
|------|------|----------|----------|
| **文件错误** | PCD 文件不存在/损坏 | 跳过该帧，记录日志 | "文件读取失败: xxx.pcd" |
| **格式错误** | 点云数据为空/维度不对 | 跳过该帧 | "无效的点云数据" |
| **算法错误** | 算法内部异常 | 使用空结果继续 | "算法处理失败: [原因]" |
| **资源不足** | 内存不足/OOM | 暂停播放，提示用户 | "内存不足，请关闭残留模式" |
| **渲染错误** | OpenGL 错误 | 重启 Visualizer | "渲染异常，已重置视图" |
| **配置错误** | 参数非法 | 使用默认值 | "配置错误，使用默认设置" |

### 9.2 日志系统

```python
import logging
from datetime import datetime

def setup_logger(name: str, log_file: str = None) -> logging.Logger:
    """
    配置日志系统
    
    Output:
    - 控制台 (INFO level)
    - 文件 (DEBUG level, 可选)
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    
    # 控制台 Handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # 文件 Handler (可选)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(message)s'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    
    return logger

# 全局 Logger
logger = setup_logger('PointCloudPlayer')
```

### 9.3 异常安全模式

```python
class SafeExecutor:
    """
    安全执行器 - 确保异常不会导致崩溃
    
    Usage:
        with SafeExecutor("load_pcd") as safe:
            result = risky_operation()
        if safe.failed:
            handle_error(safe.error)
    """
    
    def __init__(self, operation_name: str):
        self.operation = operation_name
        self.error = None
        self.failed = False
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.failed = True
            self.error = f"[{self.operation}] {exc_type.__name__}: {exc_val}"
            logger.error(self.error)
            return True  # 吞掉异常，转换为错误标志
        return False
```

---

## 10. 配置管理

### 10.1 配置文件结构 (config.json)

```json
{
    "application": {
        "name": "PointCloud Player",
        "version": "1.0.0",
        "language": "zh_CN"
    },
    
    "view": {
        "background_color": [1.0, 1.0, 1.0],
        "show_coordinate_system": true,
        "coordinate_system_size": 1.0,
        "show_ground_grid": true,
        "ground_grid_size": 50.0,
        "grid_divisions": 20,
        "default_fov": 60.0
    },
    
    "point_cloud": {
        "default_point_size": 2.0,
        "left_cloud_color": [0.1, 0.1, 0.1],
        "use_height_gradient": false,
        "auto_downsample_threshold": 100000
    },
    
    "tracking": {
        "show_uid_labels": true,
        "label_font_size": 16,
        "tracked_point_size": 3.0,
        "show_trajectory_lines": true,
        "trajectory_line_width": 2.0,
        "color_scheme": "hsv"
    },
    
    "performance": {
        "pcd_cache_size_mb": 500,
        "max_accumulated_frames": 300,
        "downsample_threshold": 100,
        "target_fps": 30,
        "worker_queue_size": 100
    },
    
    "behavior": {
        "loop_playback": false,
        "auto_load_last_directory": true,
        "confirm_on_backward_seek": true,
        "accumulate_on_seek_strategy": "disable",  // disable | rebuild
        "screenshot_shortcut": "Ctrl+S"
    }
}
```

### 10.2 ConfigManager 实现

```python
import json
from pathlib import Path
from typing import Any, Dict


class ConfigManager:
    """
    配置管理器
    
    Features:
    - JSON 文件持久化
    - 默认值合并
    - 运行时修改（可选保存）
    - 类型验证
    """
    
    DEFAULT_CONFIG = {
        # ... (见上文 default config)
    }
    
    def __init__(self, config_path: str = "config.json"):
        self._path = Path(config_path)
        self._config = self.DEFAULT_CONFIG.copy()
        self._load()
    
    def _load(self):
        """加载配置文件（如果存在）"""
        if self._path.exists():
            try:
                with open(self._path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                self._deep_merge(self._config, user_config)
            except Exception as e:
                logger.warning(f"Failed to load config: {e}")
    
    def save(self):
        """保存当前配置到文件"""
        with open(self._path, 'w', encoding='utf-8') as f:
            json.dump(self._config, f, indent=4, ensure_ascii=False)
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号分隔的嵌套键）
        
        Example:
            config.get('view.background_color')
            config.get('performance.max_accumulated_frames', 200)
        """
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value
    
    def set(self, key: str, value: Any):
        """设置配置值"""
        keys = key.split('.')
        target = self._config
        for k in keys[:-1]:
            if k not in target or not isinstance(target[k], dict):
                target[k] = {}
            target = target[k]
        target[keys[-1]] = value
    
    @staticmethod
    def _deep_merge(base: dict, override: dict) -> dict:
        """深度合并两个字典"""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) \
                    and isinstance(value, dict):
                ConfigManager._deep_merge(base[key], value)
            else:
                base[key] = value
        return base
```

---

## 11. 扩展性与维护性

### 11.1 插件式算法加载

```python
class AlgorithmFactory:
    """
    算法工厂 - 动态加载算法实现
    
    Supported sources:
    1. 直接实例化 (in-process)
    2. pybind11 模块 (.pyd/.so)
    3. 外部进程 (via subprocess/IPC) - 未来扩展
    """
    
    _registry = {}  # name -> class
    
    @classmethod
    def register(cls, name: str, algorithm_class):
        """注册算法类"""
        cls._registry[name] = algorithm_class
    
    @classmethod
    def create(cls, name: str, **kwargs) -> TrackingCoreInterface:
        """
        创建算法实例
        
        Args:
            name: 注册名 ('dummy', 'cpp_tracking', etc.)
            **kwargs: 传递给算法 __init__ 的参数
        """
        if name not in cls._registry:
            raise ValueError(f"Unknown algorithm: {name}")
        
        return cls._registry[name](**kwargs)
    
    @classmethod
    def list_available(cls) -> List[str]:
        """列出所有可用算法"""
        return list(cls._registry.keys())


# 使用装饰器注册
@AlgorithmFactory.register('dummy')
class DummyTrackingCore(TrackingCoreInterface):
    """空实现 - 用于测试和预览"""
    ...


@AlgorithmFactory.register('cpp_tracking')
class CppTrackingCore(TrackingCoreInterface):
    """C++ 算法的 Python 封装（pybind11）"""
    def __init__(self):
        import cpp_tracking_module
        self._core = cpp_tracking_module.TrackingCore()
    ...
```

### 11.2 事件总线（可选扩展）

对于复杂交互场景，可以引入事件总线解耦组件：

```python
class EventBus:
    """
    简单的事件总线 - 用于组件间松耦合通信
    
    Usage:
        bus.subscribe('frame_changed', callback)
        bus.publish('frame_changed', frame_id=5)
    """
    
    def __init__(self):
        self._subscribers: Dict[str, List[callable]] = {}
    
    def subscribe(self, event_type: str, callback: callable):
        """订阅事件"""
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)
    
    def unsubscribe(self, event_type: str, callback: callable):
        """取消订阅"""
        if event_type in self._subscribers:
            self._subscribers[event_type].remove(callback)
    
    def publish(self, event_type: str, **kwargs):
        """发布事件"""
        if event_type in self._subscribers:
            for callback in self._subscribers[event_type]:
                try:
                    callback(**kwargs)
                except Exception as e:
                    logger.error(f"Event handler error: {e}")
```

### 11.3 未来可能的扩展方向

| 扩展项 | 描述 | 复杂度 |
|--------|------|--------|
| **录制/导出** | 将播放过程录制成视频 | 中 |
| **批量处理** | 批量处理多个目录 | 低 |
| **多算法对比** | 同时显示多个算法的结果 | 高 |
| **远程控制** | 通过网络 API 控制 | 高 |
| **插件系统** | 支持第三方算法插件 | 高 |
| **多语言** | i18n 国际化支持 | 低 |

---

## 12. 测试要点

### 12.1 单元测试

| 模块 | 测试重点 | 示例 |
|------|----------|------|
| **PlaybackController** | 状态转换、帧边界、目录加载 | `test_seek_beyond_range()` |
| **WorkerThread** | 队列管理、取消机制、异常处理 | `test_cancel_during_process()` |
| **AccumulationManager** | 累积逻辑、上限淘汰、重建 | `test_max_frames_limit()` |
| **ConfigManager** | 配置加载、默认值合并、类型验证 | `test_missing_config_key()` |
| **TrackingCoreInterface** | 接口契约、生命周期 | `test_reset_clears_state()` |

### 12.2 集成测试

| 测试场景 | 验证目标 |
|----------|----------|
| **完整播放流程** | 加载目录 → 播放到结束 → 状态正确 |
| **中途暂停恢复** | 暂停 → 做其他操作 → 恢复 → 继续 |
| **快速拖拽进度条** | 多次快速跳转不卡死、不崩溃 |
| **模式切换** | 预览↔播放切换时显示正确 |
| **大文件处理** | 超大 PCD 文件（>100MB）不 OOM |
| **长时间运行** | 连续播放 1000+ 帧无内存泄漏 |

### 12.3 性能测试

```python
def benchmark_loading(directory: str, num_iterations: int = 10):
    """基准测试：PCD 文件加载速度"""
    import time
    
    files = [f for f in os.listdir(directory) if f.endswith('.pcd')]
    
    times = []
    for _ in range(num_iterations):
        start = time.perf_counter()
        for f in files[:100]:  # 采样 100 个文件
            o3d.io.read_point_cloud(os.path.join(directory, f))
        elapsed = time.perf_counter() - start
        times.append(elapsed)
    
    print(f"Average: {np.mean(times):.2f}s")
    print(f"Min: {np.min(times):.2f}s")
    print(f"Max: {np.max(times):.2f}s")
```

---

## 附录 A: 文件结构

```
UI/
├── ui.md                          # 本文档
├── main.py                        # 程序入口（parse_args, create_algorithm, main）
├── config.json                    # 配置文件
├── requirements.txt               # Python 依赖
│
├── core/                          # 核心模块（纯逻辑）
│   ├── __init__.py
│   ├── interfaces.py              # TrackingCoreInterface, TrackingResult, TrackedObject,
│   │                               # AlgorithmState, DummyTrackingCore（仅用于预览模式）
│   ├── algorithms/
│   │   ├── __init__.py
│   │   └── real_tracking_core.py   # RealTrackingCore（完整 DBSCAN+TrackManager 流程）
│   ├── controller.py              # PlaybackController（播放状态和帧序列管理）
│   ├── accumulator.py             # AccumulationManager（残留模式几何体管理）
│   ├── synchronizer.py            # FrameSynchronizer（帧顺序执行同步）
│   └── models.py                  # Task, TaskResult, FrameData, FrameCache, FrameCacheEntry
│
├── ui/                            # GUI 组件
│   ├── __init__.py
│   ├── main_window.py             # MainWindow（三视图布局：原始/聚类/轨迹）
│   ├── widgets/
│   │   ├── __init__.py
│   │   ├── open3d_widget.py       # Open3DWidget（matplotlib 后端渲染）
│   │   └── control_panel.py       # ControlPanel（播放控制 UI）
│   └── styles/
│       └── style.qss              # 样式表
│
├── workers/                       # 线程相关
│   ├── __init__.py
│   └── worker_thread.py           # WorkerThread（含帧缓存机制）
│
└── utils/                         # 工具函数
    ├── __init__.py
    ├── logger.py                  # 日志配置
    ├── color_utils.py             # 颜色工具（UID→颜色映射）
    ├── point_cloud_utils.py       # 点云处理工具（PCD 加载、降采样）
    └── config_manager.py          # ConfigManager（JSON 配置读写）
```

> **v2.0 修订说明**：
> - DummyTrackingCore 定义在 `core/interfaces.py` 中，未单独成文件
> - RealTrackingCore 已实现于 `core/algorithms/real_tracking_core.py`
> - 无 factory.py、cache.py、custom_widgets.py、resources/、tests/ 目录
> - 渲染后端实际使用 matplotlib（非 Open3D Visualizer）
> - 布局为三视图（左=原始点云、中=聚类质心、右=轨迹线+图例）
> - WorkerThread 内置帧缓存（`_frame_cache: Dict[int, FrameCacheEntry]`）
> - ControlPanel 为独立第四列，无残留/累积复选框（pause 信号替代 accumulate）
> - MainWindow 引入 generation 代次机制过滤过期结果

---

## 附录 B: 常见问题 (FAQ)

### Q1: Open3D 嵌入 PyQt5 时闪烁或黑屏？

**A:** 这是常见的兼容性问题，解决方案：

1. **首选方案**：使用 OffscreenRenderer（本文 4.1.2 方案 B）
2. **备选方案**：确保在 `showEvent` 中才创建 Visualizer
3. **检查 OpenGL 版本**：某些集成显卡兼容性差

### Q2: 工作线程发送大量点云数据时卡顿？

**A:** 

1. 使用 `copy=False` 或共享内存（numpy 共享数组）
2. 对于超大点云（>50万点），在工作线程中先降采样
3. 考虑使用 `QImage` 传递渲染好的图像而非原始点云

### Q3: 残留模式下越来越慢？

**A:** 这是预期行为，缓解措施：

1. 设置合理的 `max_accumulated_frames`（建议 200-300）
2. 启用旧帧降采样（见 AccumulationManager）
3. 监控几何体数量，超过阈值时提示用户

### Q4: 如何接入自己的 C++ 算法？

**A:** 

1. 使用 pybind11 封装你的 C++ 类
2. 让封装类继承 `TrackingCoreInterface`
3. 使用 `AlgorithmFactory.register('my_algo', MyCppWrapper)` 注册
4. 在创建 MainWindow 时传入：`MainWindow(tracking_core=create('my_algo'))`

### Q5: 切换目录时程序无响应？

**A:** 可能的原因：

1. **目录扫描阻塞**：文件太多时扫描耗时，应在后台线程执行
2. **工作线程未响应取消**：检查算法是否有死循环
3. **解决**：使用 `QProgressDialog` + 后台扫描

### Q6: 如何调试算法？

**A:** 

1. 使用 DummyTrackingCore 验证 UI 逻辑正确
2. 在 `process_frame` 入口处打日志
3. 使用 `timeit` 测量算法耗时
4. 可视化中间结果（临时添加到右侧窗口）

---

## 附录 C: 修订记录

| 版本 | 日期 | 作者 | 修订内容 |
|------|------|------|----------|
| v1.0 | 2026-05-31 | 架构组 | 初始版本 |
| v2.1 | 2026-06-04 | 架构组 | 移除降级模式，RealTrackingCore初始化失败直接返回错误 |

---

> **文档结束**
> 
> 如有疑问或建议，请联系项目组或在 Issue Tracker 中提交反馈。
