# DetectNode 跟踪模式问题修复方案

## 一、问题概述

### 1.1 预期功能

在**跟踪模式**下：
- **左图**：播放原始加载的PCD点云
- **中图**：播放PCD点云聚类之后的簇点（质心）
- **右图**：接收每帧上报轨迹，根据上报点绘制轨迹
  - 如果之前没有上报过，则绘制一个散点
  - 如果已经上报过，则绘制一个散点并连接上一帧散点

### 1.2 当前问题

跟踪模式下播放按钮失效，三个图都没有图像显示。

---

## 二、根本原因分析

### 2.1 根因定位

经过代码分析，**根本原因是 `RealTrackingCore` 初始化失败**，导致跟踪模式下所有帧处理都返回失败结果。

可能的失败原因：
1. `cluster_binding` C++扩展未编译或导入失败
2. `track_binding` C++扩展未编译或导入失败
3. `DetectMainProcess` 导入失败

### 2.2 问题链路

```
用户选择目录 → 目录加载成功 → 切换到跟踪模式 → 点击播放
        ↓
模式切换逻辑 (_on_mode_changed)
        ↓
重置算法 (_tracking_core.reset())
        ↓
Worker处理帧任务 (_execute_task)
        ↓
RealTrackingCore.process_frame() 返回 success=False
        ↓
_on_result_ready 收到失败结果 → _stop_playback()
        ↓
三图无显示，播放停止
```

---

## 三、修改方案

### 3.1 方案一：建立UI侧日志码模块（P0）

#### 3.1.1 创建日志码配置文件

**文件路径**: `UI/utils/error_codes.py`

```python
"""
日志码配置模块

定义系统级日志码，便于快速定位问题。
日志码格式: [模块缩写]-[序号]
- CORE: 核心算法模块 (0xxx)
- WORK: 工作线程模块 (1xxx)
- UI:   UI界面模块 (2xxx)
- MAIN: 主流程模块 (3xxx)
"""

from enum import Enum
from typing import Callable, Optional
from dataclasses import dataclass
from datetime import datetime
import os
import threading


class ErrorLevel(Enum):
    """错误级别"""
    DEBUG = "DEBUG"      # 调试信息
    INFO = "INFO"       # 一般信息
    WARNING = "WARNING" # 警告
    ERROR = "ERROR"     # 错误
    CRITICAL = "CRITICAL"  # 严重错误


@dataclass
class LogEntry:
    """日志条目"""
    timestamp: str
    code: str
    level: ErrorLevel
    message: str
    module: str


class ErrorCodeManager:
    """错误码管理器"""

    # CORE模块错误码 (0xxx)
    CORE_INIT_FAILED = ("CORE-0001", ErrorLevel.CRITICAL, "核心初始化失败")
    CORE_STATE_ERROR = ("CORE-0002", ErrorLevel.ERROR, "核心状态错误")
    CORE_PROCESS_FAILED = ("CORE-0003", ErrorLevel.ERROR, "帧处理失败")
    CORE_IMPORT_FAILED = ("CORE-0004", ErrorLevel.CRITICAL, "模块导入失败")
    CORE_RESET_FAILED = ("CORE-0005", ErrorLevel.WARNING, "核心重置失败")

    # WORK模块错误码 (1xxx)
    WORK_QUEUE_FULL = ("WORK-1001", ErrorLevel.WARNING, "任务队列已满")
    WORK_CANCEL = ("WORK-1002", ErrorLevel.INFO, "任务已取消")
    WORK_TIMEOUT = ("WORK-1003", ErrorLevel.WARNING, "任务处理超时")
    WORK_CACHE_CLEAR = ("WORK-1004", ErrorLevel.INFO, "帧缓存已清空")

    # UI模块错误码 (2xxx)
    UI_MODE_CHANGE = ("UI-2001", ErrorLevel.INFO, "模式切换")
    UI_PLAY_START = ("UI-2002", ErrorLevel.INFO, "播放开始")
    UI_PLAY_STOP = ("UI-2003", ErrorLevel.INFO, "播放停止")
    UI_DIR_LOADED = ("UI-2004", ErrorLevel.INFO, "目录加载成功")
    UI_DIR_FAILED = ("UI-2005", ErrorLevel.ERROR, "目录加载失败")

    # MAIN模块错误码 (3xxx)
    MAIN_INIT_SUCCESS = ("MAIN-3001", ErrorLevel.INFO, "主流程初始化成功")
    MAIN_FRAME_PROCESSED = ("MAIN-3002", ErrorLevel.DEBUG, "帧处理完成")

    def __init__(self, log_file_path: Optional[str] = None):
        """
        初始化日志管理器

        Args:
            log_file_path: 日志文件路径，默认保存在 UI/logs/ui.log
        """
        if log_file_path is None:
            log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
            os.makedirs(log_dir, exist_ok=True)
            log_file_path = os.path.join(log_dir, 'ui.log')

        self._log_file = log_file_path
        self._lock = threading.Lock()
        self._callbacks: list = []

    def log(self, code_tuple: tuple, message: str = "", module: str = ""):
        """
        记录日志

        Args:
            code_tuple: 错误码元组，如 ErrorCodeManager.CORE_INIT_FAILED
            message: 附加消息
            module: 调用模块名称
        """
        code, level, default_msg = code_tuple
        full_message = f"{default_msg}" if not message else f"{default_msg}: {message}"

        entry = LogEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            code=code,
            level=level,
            message=full_message,
            module=module
        )

        # 线程安全写入
        with self._lock:
            self._write_to_file(entry)
            self._notify_callbacks(entry)

    def _write_to_file(self, entry: LogEntry):
        """写入日志文件"""
        try:
            with open(self._log_file, 'a', encoding='utf-8') as f:
                f.write(
                    f"[{entry.timestamp}] [{entry.level.value}] [{entry.code}] "
                    f"[{entry.module}] {entry.message}\n"
                )
        except Exception as e:
            print(f"Failed to write log: {e}")

    def _notify_callbacks(self, entry: LogEntry):
        """通知回调"""
        for callback in self._callbacks:
            try:
                callback(entry)
            except Exception:
                pass

    def add_callback(self, callback: Callable[[LogEntry], None]):
        """添加日志回调（用于UI实时显示）"""
        self._callbacks.append(callback)


# 全局实例
error_logger = ErrorCodeManager()


# 便捷函数
def log_error(code: tuple, message: str = "", module: str = ""):
    """记录错误日志"""
    error_logger.log(code, message, module)


def log_info(code: tuple, message: str = "", module: str = ""):
    """记录信息日志"""
    error_logger.log(code, message, module)


def log_warning(code: tuple, message: str = "", module: str = ""):
    """记录警告日志"""
    error_logger.log(code, message, module)


# 使用示例
if __name__ == "__main__":
    log_error(ErrorCodeManager.CORE_INIT_FAILED, "cluster_binding not found", "RealTrackingCore")
    log_info(ErrorCodeManager.UI_DIR_LOADED, "/path/to/pcd", "MainWindow")
```

#### 3.1.2 关键位置添加日志记录

**文件**: `UI/core/algorithms/real_tracking_core.py`

```python
# 在 initialize 方法中添加
def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
    from utils.error_codes import log_error, log_info, ErrorCodeManager

    if self._process_class is None:
        log_error(
            ErrorCodeManager.CORE_IMPORT_FAILED,
            "DetectMainProcess not available",
            "RealTrackingCore"
        )
        self._state = AlgorithmState.ERROR
        return False

    try:
        self._process = self._process_class(...)
        success = self._process.initialize()

        if success:
            self._state = AlgorithmState.READY
            log_info(ErrorCodeManager.MAIN_INIT_SUCCESS, "RealTrackingCore", "RealTrackingCore")
            return True
        else:
            log_error(ErrorCodeManager.CORE_INIT_FAILED, "initialize() returned False", "RealTrackingCore")
            self._state = AlgorithmState.ERROR
            return False
    except Exception as e:
        log_error(ErrorCodeManager.CORE_INIT_FAILED, str(e), "RealTrackingCore")
        self._state = AlgorithmState.ERROR
        return False
```

**文件**: `UI/workers/worker_thread.py`

```python
# 在 _execute_task 方法中添加
def _execute_task(self, task: Task) -> TaskResult:
    from utils.error_codes import log_error, log_info, ErrorCodeManager

    # ... 省略代码 ...

    # 处理完成后检查结果
    if not tracking_result.success:
        log_error(
            ErrorCodeManager.CORE_PROCESS_FAILED,
            f"mode={task.mode}, frame={task.frame_id}: {tracking_result.error_message}",
            "WorkerThread"
        )
        return TaskResult(
            success=False,
            frame_id=task.frame_id,
            error_message=tracking_result.error_message,
            generation=task.generation
        )

    log_info(
        ErrorCodeManager.MAIN_FRAME_PROCESSED,
        f"frame={task.frame_id}, objects={len(tracking_result.objects)}",
        "WorkerThread"
    )
```

---

### 3.2 方案二：修复模式切换逻辑（P0）

#### 3.2.1 问题分析

**当前逻辑问题**：
1. 模式切换时调用 `_tracking_core.reset()`（第506行），如果是 `play` 模式会重置算法
2. 但没有考虑预览模式下的播放状态

**用户需求**：
- 两个模式之间的目录加载是互通的
- 模式切换时路径不变，状态应该一致
- 不需要重新刷新帧

#### 3.2.2 修改方案

**文件**: `UI/ui/main_window.py`

```python
def _on_mode_changed(self, new_mode: str):
    """预览/播放模式切换"""
    from utils.error_codes import log_info, log_error, ErrorCodeManager

    # 0. 记录模式切换
    log_info(ErrorCodeManager.UI_MODE_CHANGE, f"{self._current_mode} -> {new_mode}", "MainWindow")

    # 1. 如果正在播放，先停止播放（状态同步）
    if self._controller.is_playing:
        self._stop_playback()
        log_info(ErrorCodeManager.UI_PLAY_STOP, "Mode change triggered", "MainWindow")

    # 2. 如果正在处理任务，先取消
    if self._worker.is_processing:
        self._worker.cancel_all()
        QThread.msleep(200)

    # 3. 清除取消标志
    self._worker.clear_cancel_flag()

    # 4. 更新模式
    self._current_mode = new_mode
    self._controller.mode = new_mode

    # 5. 保持播放按钮状态与控制器一致
    # 如果之前没有在播放，播放按钮应保持未启用状态
    # 如果之前在播放，已通过 _stop_playback() 重置
    self._control_panel.set_play_state(self._controller.is_playing)

    # 6. 清空三图视图（仅右图需要清空轨迹）
    self._left_widget.begin_batch()
    self._middle_widget.begin_batch()
    self._right_widget.begin_batch()
    try:
        self._left_widget.clear_all_geometries()
        self._middle_widget.clear_all_geometries()
        self._right_widget.clear_all_geometries()
    finally:
        self._left_widget.end_batch()
        self._middle_widget.end_batch()
        self._right_widget.end_batch()

    # 7. 清空轨迹历史
    self._track_history.clear()

    # 8. 重置seeking标志
    self._controller.is_seeking_backward = False

    # 9. 重置算法状态（切换到任何模式都重置，保证状态一致）
    self._tracking_core.reset()

    # 10. 清除帧缓存和任务队列
    self._worker.clear_cache()
    self._worker.clear_queue()

    # 11. 重新显示当前帧（不刷新，只是重新绘制）
    current = self._controller.current_frame
    if self._controller.total_frames > 0:
        self._enqueue_frame_task(current)
        log_info(ErrorCodeManager.UI_DIR_LOADED, f"Reload frame {current}", "MainWindow")

    # 12. 更新UI提示
    mode_text = "预览" if new_mode == 'preview' else "跟踪"
    self._update_status(f"模式已切换: {mode_text}")
```

---

### 3.3 方案三：增强RealTrackingCore错误处理和降级方案（P0）

#### 3.3.1 问题分析

`RealTrackingCore` 初始化失败后，`process_frame` 会返回 `success=False`，导致：
1. 左图无法显示原始点云
2. 中图无法显示聚类质心
3. 右图无法显示轨迹

#### 3.3.2 修改方案

**文件**: `UI/core/algorithms/real_tracking_core.py`

```python
def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
    from utils.error_codes import log_error, log_info, log_warning, ErrorCodeManager

    # 检查能否导入 DetectMainProcess
    if self._process_class is None:
        log_warning(
            ErrorCodeManager.CORE_IMPORT_FAILED,
            "DetectMainProcess not available, using fallback",
            "RealTrackingCore"
        )
        # 启用降级模式：使用 DummyTrackingCore
        self._use_fallback = True
        self._fallback_core = DummyTrackingCore()
        self._fallback_core.initialize()
        self._state = AlgorithmState.READY
        log_info(ErrorCodeManager.MAIN_INIT_SUCCESS, "Fallback mode enabled", "RealTrackingCore")
        return True

    try:
        self._process = self._process_class(...)
        success = self._process.initialize()

        if success:
            self._state = AlgorithmState.READY
            self._use_fallback = False
            log_info(ErrorCodeManager.MAIN_INIT_SUCCESS, "Real tracking core initialized", "RealTrackingCore")
            return True
        else:
            # 初始化返回False，尝试降级
            log_warning(
                ErrorCodeManager.CORE_INIT_FAILED,
                "initialize() returned False, trying fallback",
                "RealTrackingCore"
            )
            return self._try_initialize_fallback()

    except Exception as e:
        log_error(
            ErrorCodeManager.CORE_INIT_FAILED,
            str(e),
            "RealTrackingCore"
        )
        # 尝试降级
        return self._try_initialize_fallback()


def _try_initialize_fallback(self) -> bool:
    """尝试初始化降级核心"""
    from utils.error_codes import log_info, ErrorCodeManager

    try:
        self._fallback_core = DummyTrackingCore()
        self._fallback_core.initialize()
        self._state = AlgorithmState.READY
        self._use_fallback = True
        log_info(
            ErrorCodeManager.MAIN_INIT_SUCCESS,
            "Fallback to DummyTrackingCore",
            "RealTrackingCore"
        )
        return True
    except Exception as e:
        log_error(
            ErrorCodeManager.CORE_INIT_FAILED,
            f"Fallback also failed: {e}",
            "RealTrackingCore"
        )
        self._state = AlgorithmState.ERROR
        return False


def process_frame(self, frame_points: np.ndarray, timestamp: float) -> TrackingResult:
    from utils.error_codes import log_error, log_info, ErrorCodeManager

    # 降级模式
    if self._use_fallback:
        return self._fallback_core.process_frame(frame_points, timestamp)

    # 正常模式
    if self._state != AlgorithmState.READY:
        log_error(
            ErrorCodeManager.CORE_STATE_ERROR,
            f"Invalid state: {self._state.name}",
            "RealTrackingCore"
        )
        return TrackingResult(
            frame_id=0,
            objects=[],
            timestamp=timestamp,
            success=False,
            error_message=f"Algorithm not ready. State: {self._state.name}"
        )

    try:
        result = self._process.process_frame(frame_points, timestamp)

        if not result['success']:
            log_error(
                ErrorCodeManager.CORE_PROCESS_FAILED,
                result.get('error', 'Unknown error'),
                "RealTrackingCore"
            )

        # 构建返回值（保持原有逻辑）
        objects = []
        report_data = result.get('report_data', [])

        # ... 其余构建 objects 的逻辑保持不变 ...

        return TrackingResult(
            frame_id=result.get('frame_count', 0),
            objects=objects,
            timestamp=timestamp,
            processing_time=(time.time() - start_time) * 1000,
            success=result['success'],
            error_message=result.get('error', ''),
            metadata={
                'centroids': result.get('centroids', np.array([])),
                'labels': result.get('labels', np.array([], dtype=np.int32))
            }
        )

    except Exception as e:
        log_error(
            ErrorCodeManager.CORE_PROCESS_FAILED,
            str(e),
            "RealTrackingCore"
        )
        return TrackingResult(
            frame_id=self._process.frame_count if self._process else 0,
            objects=[],
            timestamp=timestamp,
            success=False,
            error_message=str(e)
        )
```

---

### 3.4 方案四：修复播放按钮状态同步（P1）

#### 3.4.1 问题分析

**当前问题**：
1. 预览模式下点击播放，然后切换到跟踪模式，播放按钮状态不同步
2. 模式切换时没有更新播放按钮状态

#### 3.4.2 修改方案

**文件**: `UI/ui/main_window.py`

在 `_on_mode_changed` 方法中（已在方案二中包含）：

```python
# 5. 保持播放按钮状态与控制器一致
self._control_panel.set_play_state(self._controller.is_playing)
```

**文件**: `UI/ui/control_panel.py`

增强 `set_play_state` 方法：

```python
def set_play_state(self, is_playing: bool):
    """
    设置播放状态

    Args:
        is_playing: True表示正在播放，False表示停止/暂停
    """
    self._is_playing = is_playing
    self._btn_play.setEnabled(not is_playing)
    self._btn_pause.setEnabled(is_playing)

    # 调试日志
    logger.debug(f"Play state changed: is_playing={is_playing}")
```

---

### 3.5 方案五：优化轨迹数据结构与增量绘制（P1）

#### 3.5.1 问题分析

当前轨迹数据结构在 `main_window.py` 中：

```python
self._track_history = {}  # uid → list of (x, y, z)
```

存在以下问题：
1. 使用普通字典，每次模式切换都清空
2. 没有考虑轨迹的持久化和增量更新
3. 缓存命中时轨迹数据可能丢失

#### 3.5.2 轨迹数据结构设计

**文件**: `UI/core/models.py`

```python
from dataclasses import dataclass, field
from typing import Dict, List, Tuple
import numpy as np


@dataclass
class Trajectory:
    """单条轨迹数据"""
    uid: int                          # 轨迹唯一ID
    points: List[Tuple[float, float, float]] = field(default_factory=list)  # 轨迹点列表
    line_handle: int = -1            # Open3D线段句柄（用于增量更新）
    scatter_handle: int = -1         # Open3D散点句柄（用于最新点）

    def add_point(self, point: Tuple[float, float, float]):
        """添加新轨迹点"""
        self.points.append(point)

    def get_last_point(self) -> Optional[Tuple[float, float, float]]:
        """获取最新点"""
        return self.points[-1] if self.points else None

    def get_previous_point(self) -> Optional[Tuple[float, float, float]]:
        """获取次新点"""
        return self.points[-2] if len(self.points) >= 2 else None

    @property
    def point_count(self) -> int:
        """轨迹点数量"""
        return len(self.points)


class TrajectoryManager:
    """
    轨迹管理器

    负责管理所有轨迹的生命周期和增量更新。
    """

    def __init__(self):
        # 使用字典存储轨迹：uid -> Trajectory
        self._trajectories: Dict[int, Trajectory] = {}

    def add_or_update_trajectory(self, uid: int, point: Tuple[float, float, float]) -> Trajectory:
        """
        添加或更新轨迹

        Args:
            uid: 轨迹ID
            point: 新增的点

        Returns:
            对应的Trajectory对象
        """
        if uid not in self._trajectories:
            self._trajectories[uid] = Trajectory(uid=uid)

        trajectory = self._trajectories[uid]
        trajectory.add_point(point)
        return trajectory

    def get_trajectory(self, uid: int) -> Optional[Trajectory]:
        """获取指定ID的轨迹"""
        return self._trajectories.get(uid)

    def has_trajectory(self, uid: int) -> bool:
        """检查轨迹是否存在"""
        return uid in self._trajectories

    def get_all_trajectories(self) -> Dict[int, Trajectory]:
        """获取所有轨迹"""
        return dict(self._trajectories)

    def clear(self):
        """清空所有轨迹"""
        self._trajectories.clear()

    def remove_trajectory(self, uid: int):
        """移除指定轨迹"""
        if uid in self._trajectories:
            del self._trajectories[uid]

    @property
    def trajectory_count(self) -> int:
        """轨迹数量"""
        return len(self._trajectories)

    def get_trajectory_points(self, uid: int) -> np.ndarray:
        """获取轨迹点数组（用于绘制）"""
        trajectory = self._trajectories.get(uid)
        if trajectory and trajectory.points:
            return np.array(trajectory.points)
        return np.array([])
```

#### 3.5.3 增量绘制逻辑

**文件**: `UI/ui/widgets/open3d_widget.py`

在 `Open3DWidget` 类中添加增量绘制方法：

```python
def add_trajectory_incremental(self,
                                uid: int,
                                new_point: np.ndarray,
                                color: Tuple[float, float, float],
                                trajectory: 'Trajectory' = None):
    """
    增量绘制轨迹

    Args:
        uid: 轨迹ID
        new_point: 新增的点 (3,)
        color: 轨迹颜色
        trajectory: Trajectory对象（如果提供，可以获取历史点）
    """
    from utils.logger import logger

    # 如果有历史轨迹且点数>=2，更新线段
    if trajectory and len(trajectory.points) >= 2:
        points_array = np.array(trajectory.points)

        # 删除旧线段（如果存在）
        line_name = f"trajectory_line_{uid}"
        if line_name in self._geometries:
            self._vis.remove_geometry(self._geometries[line_name])
            del self._geometries[line_name]

        # 添加新线段
        line_set = o3d.geometry.LineSet()
        line_set.points = o3d.utility.Vector3dVector(points_array)
        line_set.lines = o3d.utility.Vector2iVector(
            [[i, i + 1] for i in range(len(points_array) - 1)]
        )
        line_set.paint_uniform_color(color)

        self._vis.add_geometry(line_set)
        self._geometries[line_name] = line_set

        logger.debug(f"Updated trajectory line: uid={uid}, points={len(trajectory.points)}")
    else:
        # 第一个点，绘制散点
        scatter_name = f"trajectory_scatter_{uid}"
        if scatter_name not in self._geometries:
            sphere = o3d.geometry.TriangleMesh.create_sphere(radius=5.0)
            sphere.paint_uniform_color(color)
            sphere.translate(new_point)

            self._vis.add_geometry(sphere)
            self._geometries[scatter_name] = sphere

            logger.debug(f"Added trajectory scatter: uid={uid}")


def update_trajectory(self, uid: int, points: np.ndarray, color: Tuple[float, float, float]):
    """
    完整更新轨迹（替换方式）

    Args:
        uid: 轨迹ID
        points: 轨迹点数组 (N, 3)
        color: 轨迹颜色
    """
    line_name = f"trajectory_{uid}"

    # 删除旧轨迹
    if line_name in self._geometries:
        self._vis.remove_geometry(self._geometries[line_name])

    if len(points) >= 2:
        # 绘制线段
        line_set = o3d.geometry.LineSet()
        line_set.points = o3d.utility.Vector3dVector(points)
        line_set.lines = o3d.utility.Vector2iVector(
            [[i, i + 1] for i in range(len(points) - 1)]
        )
        line_set.paint_uniform_color(color)

        self._vis.add_geometry(line_set)
        self._geometries[line_name] = line_set
    elif len(points) == 1:
        # 绘制散点
        sphere = o3d.geometry.TriangleMesh.create_sphere(radius=5.0)
        sphere.paint_uniform_color(color)
        sphere.translate(points[0])

        self._vis.add_geometry(sphere)
        self._geometries[line_name] = sphere
```

#### 3.5.4 主窗口中的轨迹更新逻辑

**文件**: `UI/ui/main_window.py`

```python
def _update_right_view(self, tracking_result, frame_id: int,
                      should_accumulate: bool):
    """更新右侧轨迹视图（使用增量绘制）"""
    from utils.logger import logger

    self._right_widget.begin_batch()
    try:
        # 导入轨迹管理器
        from core.models import TrajectoryManager

        if not should_accumulate:
            # 清空所有轨迹
            self._right_widget.clear_all_geometries()
            self._track_history.clear()
            logger.debug("Cleared all trajectories")

        for obj in tracking_result.objects:
            uid = obj.uid
            color = get_uid_color(uid)

            # 检查轨迹是否已存在
            if uid not in self._track_history:
                # 新轨迹
                self._track_history[uid] = []
                logger.debug(f"New trajectory: uid={uid}")
            else:
                # 已存在轨迹
                pass

            # 添加新点
            self._track_history[uid].append(obj.center)

            # 增量绘制
            trajectory_points = np.array(self._track_history[uid])
            self._right_widget.update_trajectory(
                uid=uid,
                points=trajectory_points,
                color=color
            )

        # 更新图例
        self._right_widget.clear_legend()
        for uid in self._track_history.keys():
            self._right_widget.add_legend_entry(
                label=f"ID {uid}",
                color=get_uid_color(uid)
            )
        self._right_widget.finalize_legend()

    finally:
        self._right_widget.end_batch()
```

---

## 四、修改文件清单

| 序号 | 文件路径 | 修改内容 | 优先级 |
|-----|---------|---------|--------|
| 1 | `UI/utils/error_codes.py` | 新建日志码配置模块 | P0 |
| 2 | `UI/core/algorithms/real_tracking_core.py` | 增强错误处理，添加降级方案，添加日志 | P0 |
| 3 | `UI/workers/worker_thread.py` | 添加日志记录 | P0 |
| 4 | `UI/ui/main_window.py` | 修复模式切换逻辑，修复播放按钮状态同步 | P0 |
| 5 | `UI/core/models.py` | 添加轨迹数据结构 | P1 |
| 6 | `UI/ui/widgets/open3d_widget.py` | 添加增量绘制方法 | P1 |

---

## 五、验证测试计划

### 5.1 单元测试

1. **日志码模块测试**
   - 测试日志写入文件
   - 测试回调机制
   - 测试线程安全

2. **轨迹管理器测试**
   - 测试轨迹增删改查
   - 测试轨迹点数组转换

### 5.2 集成测试

1. **初始化流程测试**
   - 测试 RealTrackingCore 正常初始化
   - 测试 RealTrackingCore 降级初始化
   - 测试日志输出验证

2. **模式切换测试**
   - 预览模式 → 跟踪模式：状态保持一致
   - 跟踪模式 → 预览模式：状态保持一致
   - 播放中切换模式：播放停止

3. **播放功能测试**
   - 预览模式下播放
   - 跟踪模式下播放
   - 模式切换后继续播放

---

## 六、风险评估

| 风险 | 评估 | 缓解措施 |
|-----|------|---------|
| 修改范围过大 | 中 | 分批次提交，每次只修改一个方案 |
| 影响预览模式 | 低 | 预览模式使用独立核心，影响最小 |
| 日志文件过大 | 低 | 设置日志轮转机制 |
| 轨迹数据结构变化 | 中 | 保持向后兼容，提供默认参数 |

---

## 七、建议实施顺序

1. **阶段一**：建立日志码模块（方案一）
   - 先验证问题根因
   - 快速定位问题

2. **阶段二**：修复核心初始化和降级（方案三）
   - 解决根因问题
   - 保证基本功能可用

3. **阶段三**：修复模式切换逻辑（方案二、四）
   - 保证模式切换状态一致
   - 修复播放按钮状态同步

4. **阶段四**：优化轨迹数据结构（方案五）
   - 提升轨迹绘制性能
   - 改善代码可维护性

---

*文档版本: v1.0*
*创建日期: 2026-06-05*
