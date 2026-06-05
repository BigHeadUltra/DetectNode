"""
累积管理器模块

参考 ui.md 第5.2节，控制残留模式的几何体管理。
"""

from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from core.models import FrameCache
from utils.logger import logger


class AccumulationManager:
    """
    累积管理器 - 控制残留模式的几何体管理

    功能：
    - 保留历史帧的点云，形成轨迹累积效果
    - 滑动窗口控制内存使用
    - 旧帧降采样优化渲染性能
    - 支持向后跳转时的累积重建
    """

    def __init__(self, max_frames: int = 300, downsample_threshold: int = 100):
        """
        初始化累积管理器

        Args:
            max_frames: 最大累积帧数（滑动窗口大小）
            downsample_threshold: 开始降采样的帧龄阈值
        """
        self._max_frames = max_frames
        self._downsample_threshold = downsample_threshold

        # 存储历史帧数据（轻量级：只有点和颜色，不含 O3D 对象）
        self._history: Dict[int, FrameCache] = {}
        self._frame_order: List[int] = []  # 维护帧顺序

        logger.info(f"AccumulationManager initialized (max_frames={max_frames})")

    def add_frame(self, frame_id: int, points: np.ndarray,
                  colors: Optional[np.ndarray] = None):
        """
        添加新帧到累积缓冲区

        Args:
            frame_id: 帧序号
            points: 点云坐标 (N, 3)
            colors: 点颜色 (N, 3), 可选
        """
        # 如果帧已存在，更新它
        if frame_id in self._history:
            self._history[frame_id] = FrameCache(
                points=points.copy(),
                colors=colors.copy() if colors is not None else None
            )
            logger.debug(f"Frame {frame_id} updated in accumulation buffer")
            return

        # 如果超过上限，移除最老的帧（先从_history删除，再从_frame_order删除，确保原子性）
        if len(self._history) >= self._max_frames:
            oldest_id = self._frame_order.pop(0)
            self._history.pop(oldest_id, None)  # 使用pop避免KeyError
            logger.debug(f"Oldest frame {oldest_id} removed from buffer")

        # 存储数据
        self._history[frame_id] = FrameCache(
            points=points.copy(),  # 拷贝一份，避免引用问题
            colors=colors.copy() if colors is not None else None
        )
        self._frame_order.append(frame_id)

        logger.debug(f"Frame {frame_id} added to accumulation buffer "
                    f"({len(self._history)} frames total)")

    def get_accumulated_geometries(self):
        """
        获取所有累积的几何体（用于渲染）

        优化策略：
        - 旧帧降采样（体素大小随帧龄增加）
        - 相邻帧合并（如果距离很近）

        Returns:
            点云几何体列表（需要安装open3d）
        """
        try:
            import open3d as o3d
        except ImportError:
            logger.error("open3d is required for get_accumulated_geometries()")
            raise

        geometries = []

        for i, frame_id in enumerate(self._frame_order):
            cache = self._history[frame_id]

            # 计算帧龄（越老越大）
            age = len(self._frame_order) - i

            # 创建点云
            pcd = o3d.geometry.PointCloud()
            pcd.points = o3d.utility.Vector3dVector(cache.points)

            if cache.colors is not None:
                pcd.colors = o3d.utility.Vector3dVector(cache.colors)

            # 旧帧降采样
            if age > self._downsample_threshold:
                voxel_size = age * 0.01  # 体素大小随帧龄增加
                pcd = pcd.voxel_down_sample(voxel_size=voxel_size)
                logger.debug(f"Frame {frame_id} downsampled (age={age}, "
                           f"voxel_size={voxel_size:.3f})")

            geometries.append(pcd)

        return geometries

    def clear(self):
        """清空所有累积数据"""
        self._history.clear()
        self._frame_order.clear()
        logger.debug("Accumulation buffer cleared")

    def rebuild_up_to(self, target_frame: int,
                      loader_func: Callable[[int], Tuple[np.ndarray, Optional[np.ndarray]]]):
        """
        重建累积到指定帧（用于向后跳转）

        Args:
            target_frame: 目标帧序号
            loader_func: 帧加载函数，签名: (frame_id) -> (points, colors)
        """
        logger.info(f"Rebuilding accumulation buffer up to frame {target_frame}")
        self.clear()

        for fid in range(target_frame + 1):
            try:
                points, colors = loader_func(fid)
                self.add_frame(fid, points, colors)
            except Exception as e:
                logger.warning(f"Failed to load frame {fid} during rebuild: {e}")

        logger.info(f"Accumulation buffer rebuilt ({len(self._history)} frames)")

    @property
    def frame_count(self) -> int:
        """获取当前累积的帧数"""
        return len(self._history)

    @property
    def max_frames(self) -> int:
        """获取最大帧数限制"""
        return self._max_frames

    @max_frames.setter
    def max_frames(self, value: int):
        """设置最大帧数限制"""
        self._max_frames = max(1, value)

        # 如果当前帧数超过新限制，移除最老的帧
        while len(self._history) > self._max_frames:
            oldest_id = self._frame_order.pop(0)
            del self._history[oldest_id]

        logger.info(f"Max frames updated to {self._max_frames}")

    @property
    def is_empty(self) -> bool:
        """缓冲区是否为空"""
        return len(self._history) == 0

    def get_frame_ids(self) -> List[int]:
        """获取所有帧序号（按顺序）"""
        return self._frame_order.copy()

    def has_frame(self, frame_id: int) -> bool:
        """检查是否包含指定帧"""
        return frame_id in self._history
