"""
工作线程模块

参考 ui.md 第4.2节，负责后台任务执行、算法调用、文件I/O。
"""

import threading
import time
from queue import Empty, Full, Queue
from typing import Optional

import numpy as np
from PyQt5.QtCore import QObject, QThread, pyqtSignal

from core.interfaces import TrackingCoreInterface
from core.models import FrameCacheEntry, FrameData, Task, TaskResult
from utils.logger import logger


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
        self._core = tracking_core  # play模式使用的核心（RealTrackingCore或DummyTrackingCore）
        self._signals = WorkerSignals()
        self._task_queue: Queue = Queue(maxsize=100)  # 有界队列，防止内存溢出

        # preview模式专用的核心（只做聚类，不执行航迹管理）
        self._preview_core = None

        # 状态标志（threading.Event 是原子操作，线程安全）
        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # 默认不暂停

        # 运行状态
        self._is_running = False
        self._current_task: Optional[Task] = None
        self._lock = threading.Lock()

        # 帧结果缓存：frame_id -> FrameCacheEntry
        self._frame_cache = {}

    # ========== 公共 API ==========

    def enqueue_task(self, task: Task) -> bool:
        """
        添加任务到队列

        Args:
            task: 任务对象

        Returns:
            True: 成功入队
            False: 队列已满（应提示用户稍后重试）
        """
        try:
            self._task_queue.put_nowait(task)
            logger.debug(f"Task enqueued: frame {task.frame_id}")
            return True
        except Full:
            logger.warning("Task queue is full")
            return False

    def cancel_current(self):
        """请求取消当前正在执行的任务"""
        self._cancel_event.set()
        logger.debug("Cancel current task requested")

    def cancel_all(self):
        """取消所有待执行任务 + 请求取消当前任务"""
        # 1. 清空队列
        while not self._task_queue.empty():
            try:
                self._task_queue.get_nowait()
                self._task_queue.task_done()  # 通知队列任务已完成
            except Empty:
                break

        # 2. 通知当前任务取消
        self._cancel_event.set()
        logger.debug("Cancel all tasks requested")

    def pause(self):
        """暂停处理（当前任务会继续完成，但不开始新任务）"""
        self._pause_event.clear()
        logger.debug("Worker paused")

    def resume(self):
        """恢复处理"""
        self._pause_event.set()
        logger.debug("Worker resumed")

    def clear_queue(self):
        """仅清空队列，不影响当前任务"""
        while not self._task_queue.empty():
            try:
                self._task_queue.get_nowait()
            except Empty:
                break
        logger.debug("Task queue cleared")

    def clear_cache(self):
        """清空帧缓存（切换目录时调用）"""
        self._frame_cache.clear()
        logger.debug("Frame cache cleared")

    def clear_cancel_flag(self):
        """清除取消标志（公共接口，避免外部直接访问私有成员）"""
        self._cancel_event.clear()
        logger.debug("Cancel flag cleared")

    @property
    def signals(self) -> WorkerSignals:
        """获取信号集合"""
        return self._signals

    @property
    def is_processing(self) -> bool:
        """是否正在处理任务"""
        with self._lock:
            return self._current_task is not None

    @property
    def queue_size(self) -> int:
        """获取队列大小"""
        return self._task_queue.qsize()

    # ========== 线程主循环 ==========

    def run(self):
        """线程入口函数（不要直接调用，用 start()）"""
        self._is_running = True
        self._signals.started.emit()
        self._signals.status_changed.emit("Worker started")
        logger.info("Worker thread started")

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
            error_msg = f"Worker crashed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            self._signals.error_occurred.emit(error_msg)
        finally:
            self._is_running = False
            self._signals.finished.emit()
            logger.info("Worker thread finished")

    def _execute_task(self, task: Task) -> TaskResult:
        """执行单个任务（支持帧缓存 + 两种模式聚类）"""
        start_time = time.time()

        with self._lock:
            self._current_task = task

        try:
            if self._cancel_event.is_set():
                return TaskResult(success=False, frame_id=task.frame_id, cancelled=True,
                                 generation=task.generation)

            # ===== 缓存命中：直接返回 =====
            if task.frame_id in self._frame_cache:
                cache_entry = self._frame_cache[task.frame_id]
                from core.interfaces import TrackingResult

                # 从缓存恢复轨迹数据（解决缓存命中时右图轨迹丢失问题）
                cached_tracking = TrackingResult(
                    frame_id=task.frame_id,
                    objects=cache_entry.tracked_objects or [],  # 从缓存恢复轨迹数据
                    timestamp=task.timestamp,
                    success=True,
                    metadata={'centroids': cache_entry.centroids, 'labels': cache_entry.labels}
                )
                elapsed = (time.time() - start_time) * 1000
                logger.debug(f"Frame {task.frame_id} cache hit ({elapsed:.1f}ms)")
                return TaskResult(
                    success=True, frame_id=task.frame_id,
                    frame_data=FrameData(
                        frame_id=task.frame_id, points=cache_entry.points,
                        file_path=task.file_path, timestamp=task.timestamp
                    ),
                    tracking_result=cached_tracking,
                    total_elapsed_ms=elapsed,
                    generation=task.generation
                )

            # ===== 缓存未命中：加载PCD =====
            self._signals.status_changed.emit(f"Loading frame {task.frame_id}...")
            import open3d as o3d
            pcd = o3d.io.read_point_cloud(task.file_path)
            points = np.asarray(pcd.points, dtype=np.float64)

            if len(points) == 0:
                return TaskResult(success=False, frame_id=task.frame_id,
                                error_message=f"Empty point cloud: {task.file_path}",
                                generation=task.generation)

            if self._cancel_event.is_set():
                return TaskResult(success=False, frame_id=task.frame_id, cancelled=True,
                                 generation=task.generation)

            # ===== 运行聚类（根据模式选择核心） =====
            # preview模式：使用DummyTrackingCore（只做聚类）
            # play模式：使用传入的tracking_core（完整跟踪流程）
            if task.mode == 'preview':
                # 延迟创建preview模式的核心
                if self._preview_core is None:
                    from core.interfaces import DummyTrackingCore
                    self._preview_core = DummyTrackingCore()
                    self._preview_core.initialize()
                tracking_result = self._preview_core.process_frame(points, task.timestamp)
            else:
                tracking_result = self._core.process_frame(points, task.timestamp)
            
            if not tracking_result.success:
                from utils.error_codes import log_error, ErrorCodeManager
                log_error(
                    ErrorCodeManager.CORE_PROCESS_FAILED,
                    f"mode={task.mode}, frame={task.frame_id}: {tracking_result.error_message}",
                    "WorkerThread"
                )
                return TaskResult(success=False, frame_id=task.frame_id,
                                error_message=tracking_result.error_message,
                                generation=task.generation)
            
            # ===== 存入缓存（包含 labels 和轨迹数据） =====
            centroids = np.array([])
            labels = np.array([], dtype=np.int32)
            if tracking_result and tracking_result.metadata:
                centroids = tracking_result.metadata.get('centroids', np.array([]))
                labels = tracking_result.metadata.get('labels', np.array([], dtype=np.int32))
            self._frame_cache[task.frame_id] = FrameCacheEntry(
                points=points.copy(),
                labels=labels.copy(),
                centroids=centroids.copy(),
                tracked_objects=tracking_result.objects if tracking_result else None  # 保存轨迹数据
            )

            total_elapsed = (time.time() - start_time) * 1000
            logger.debug(f"Frame {task.frame_id} processed in {total_elapsed:.1f}ms")

            from utils.error_codes import log_info, ErrorCodeManager
            log_info(
                ErrorCodeManager.MAIN_FRAME_PROCESSED,
                f"mode={task.mode}, frame={task.frame_id}, objects={len(tracking_result.objects)}, elapsed={total_elapsed:.1f}ms",
                "WorkerThread"
            )

            return TaskResult(
                success=True, frame_id=task.frame_id,
                frame_data=FrameData(
                    frame_id=task.frame_id, points=points,
                    file_path=task.file_path, timestamp=task.timestamp
                ),
                tracking_result=tracking_result,
                total_elapsed_ms=total_elapsed,
                generation=task.generation
            )

        except FileNotFoundError:
            error_msg = f"File not found: {task.file_path}"
            logger.error(error_msg)
            return TaskResult(success=False, frame_id=task.frame_id, error_message=error_msg,
                               generation=task.generation)
        except Exception as e:
            error_msg = f"Processing error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return TaskResult(success=False, frame_id=task.frame_id, error_message=error_msg,
                               generation=task.generation)
        finally:
            with self._lock:
                self._current_task = None

    def stop(self):
        """请求线程退出（应在析构时调用）"""
        self._is_running = False
        self._cancel_event.set()
        self._pause_event.set()  # 解除暂停以便退出
        logger.debug("Worker stop requested")
