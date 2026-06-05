"""
数据模型定义模块

参考 ui.md 第3.2节，定义在工作线程和主线程间传递的数据结构。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from .interfaces import TrackingResult


@dataclass
class FrameCacheEntry:
    """单帧缓存数据（包含聚类标签和轨迹数据）"""
    points: np.ndarray
    labels: np.ndarray
    centroids: np.ndarray
    # 新增：轨迹对象列表（用于右图渲染，避免缓存命中时丢失轨迹数据）
    tracked_objects: Optional[List] = None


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
    generation: int = 0             # 目录切换代次（用于过滤过期结果）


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
    generation: int = 0             # 目录切换代次（用于过滤过期结果）


@dataclass
class FrameCache:
    """单帧缓存数据（轻量级）"""
    points: np.ndarray
    colors: Optional[np.ndarray] = None


# ========== 轨迹数据结构 ==========

@dataclass
class Trajectory:
    """单条轨迹数据"""
    uid: int                          # 轨迹唯一ID
    points: List[Tuple[float, float, float]] = field(default_factory=list)  # 轨迹点列表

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
