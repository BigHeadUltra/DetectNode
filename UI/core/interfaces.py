"""
核心接口定义模块

参考 ui.md 第3.1节，定义算法抽象接口和相关数据结构。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np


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
    metadata: Dict[str, Any] = field(default_factory=dict)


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
        metadata: 扩展元数据（如 centroids 聚类质心）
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
        raise NotImplementedError("子类必须实现shutdown方法")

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


class DummyTrackingCore(TrackingCoreInterface):
    """
    空实现的跟踪算法（用于测试和预览模式）

    在预览模式下使用，不对点云做任何处理。
    
    注意：此实现没有航迹管理和8帧延迟上报逻辑！
    每帧直接返回聚类结果，不会等待轨迹稳定。
    """

    def __init__(self):
        self._state = AlgorithmState.UNINITIALIZED
        # 在实例初始化时导入 C++ DBSCAN，避免模块导入时的循环依赖问题
        self._cpp_dbscan_class = None
        self._dbscan_instance = None  # 复用DBSCAN实例，避免每次创建
        try:
            from cluster_binding import DBSCAN
            self._cpp_dbscan_class = DBSCAN
        except ImportError:
            pass

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        self._state = AlgorithmState.READY
        # 记录初始化日志
        try:
            from utils.logger import logger
            logger.info("DummyTrackingCore initialized (preview mode, NO 8-frame delay!)")
        except ImportError:
            pass
        return True

    def process_frame(self, frame_points: np.ndarray, timestamp: float) -> TrackingResult:
        import time
        import traceback
        start_time = time.time()

        objects = []
        centroids = np.array([])
        labels = np.array([], dtype=np.int32)
        n_points = len(frame_points)
        if n_points == 0:
            return TrackingResult(
                frame_id=0, objects=[], timestamp=timestamp,
                processing_time=0.0, success=True,
                metadata={'centroids': centroids, 'labels': labels}
            )

        try:
            if self._cpp_dbscan_class is None:
                raise ImportError("C++ DBSCAN not available")
            
            # 使用 C++ DBSCAN（复用实例，避免重复创建）
            eps = 2.0
            min_pts = 5
            if self._dbscan_instance is None:
                self._dbscan_instance = self._cpp_dbscan_class(eps=eps, min_pts=min_pts)
            # 确保输入是连续的 float64 数组
            input_points = np.ascontiguousarray(frame_points, dtype=np.float64)
            labels, centroids = self._dbscan_instance.run_full(input_points)

            # 将结果转换为 TrackedObject 列表
            # 防御性编程：检查 labels 长度是否与 frame_points 一致
            if len(labels) != len(frame_points):
                try:
                    from utils.logger import logger
                    logger.warning(f"labels length ({len(labels)}) != points length ({len(frame_points)})")
                except ImportError:
                    pass
                labels = labels[:len(frame_points)] if len(labels) > len(frame_points) else np.pad(labels, (0, len(frame_points) - len(labels)), constant_values=-1)
            
            for cluster_id in range(len(centroids)):
                mask = labels == cluster_id
                if mask.any():
                    cluster_points = frame_points[mask]
                    objects.append(TrackedObject(
                        uid=cluster_id,
                        points=cluster_points,
                        center=tuple(centroids[cluster_id])
                    ))
            
            # 记录日志：DummyTrackingCore直接返回聚类结果，无8帧延迟
            try:
                from utils.logger import logger
                logger.debug(f"Direct cluster output: n_points={n_points}, n_clusters={len(centroids)}")
            except ImportError:
                pass
                
        except ImportError as e:
            # C++ DBSCAN 不可用，使用简单分割作为后备
            try:
                from utils.logger import logger
                logger.warning(f"C++ DBSCAN not available: {e}, using fallback")
            except ImportError:
                pass
            mid = n_points // 2
            if mid > 0:
                c0 = tuple(np.mean(frame_points[:mid], axis=0))
                c1 = tuple(np.mean(frame_points[mid:], axis=0))
                objects = [
                    TrackedObject(uid=0, points=frame_points[:mid], center=c0),
                    TrackedObject(uid=1, points=frame_points[mid:], center=c1),
                ]
                centroids = np.array([c0, c1])
                labels = np.concatenate([np.zeros(mid, dtype=np.int32),
                                         np.ones(n_points - mid, dtype=np.int32)])
        except Exception as e:
            # 其他错误（如 DBSCAN 运行时错误），使用简单分割作为后备
            try:
                from utils.logger import logger
                logger.error(f"DBSCAN error: {type(e).__name__}: {e}", exc_info=True)
            except ImportError:
                traceback.print_exc()
            mid = n_points // 2
            if mid > 0:
                c0 = tuple(np.mean(frame_points[:mid], axis=0))
                c1 = tuple(np.mean(frame_points[mid:], axis=0))
                objects = [
                    TrackedObject(uid=0, points=frame_points[:mid], center=c0),
                    TrackedObject(uid=1, points=frame_points[mid:], center=c1),
                ]
                centroids = np.array([c0, c1])
                labels = np.concatenate([np.zeros(mid, dtype=np.int32),
                                         np.ones(n_points - mid, dtype=np.int32)])

        elapsed = (time.time() - start_time) * 1000
        return TrackingResult(
            frame_id=0, objects=objects, timestamp=timestamp,
            processing_time=elapsed, success=True,
            metadata={'centroids': centroids, 'labels': labels}
        )

    def reset(self) -> None:
        self._state = AlgorithmState.READY

    def get_state(self) -> AlgorithmState:
        return self._state

    def shutdown(self) -> None:
        self._state = AlgorithmState.STOPPED

    def get_info(self) -> Dict[str, Any]:
        return {
            'name': 'DummyTrackingCore',
            'version': '1.0.0',
            'description': 'Empty implementation for preview mode'
        }
