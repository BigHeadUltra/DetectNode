"""
帧同步器模块

参考 ui.md 第5.3节，确保帧的顺序执行。
"""

import threading
from typing import Optional

from utils.logger import logger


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
        self._frame_completed.set()  # 初始状态为已完成

    def request_frame(self, frame_id: int) -> bool:
        """
        请求处理新帧

        只有上一个帧完成后才能请求下一个

        Args:
            frame_id: 请求的帧序号

        Returns:
            是否成功请求
        """
        with self._lock:
            if self._expected_frame == -1 or self._frame_completed.is_set():
                self._expected_frame = frame_id
                self._frame_completed.clear()
                logger.debug(f"Frame {frame_id} requested")
                return True
            logger.debug(f"Frame {frame_id} request denied, "
                        f"frame {self._expected_frame} still processing")
            return False  # 上一个帧还没完成

    def mark_completed(self, frame_id: int):
        """
        标记帧已完成

        Args:
            frame_id: 完成的帧序号
        """
        with self._lock:
            if frame_id == self._expected_frame:
                self._frame_completed.set()
                logger.debug(f"Frame {frame_id} completed")
            else:
                logger.warning(f"Frame {frame_id} completed but expected {self._expected_frame}")

    def wait_for_completion(self, timeout: float = 10.0) -> bool:
        """
        等待当前帧完成

        Args:
            timeout: 超时时间（秒）

        Returns:
            是否在超时前完成
        """
        return self._frame_completed.wait(timeout=timeout)

    def reset(self):
        """重置同步器状态"""
        with self._lock:
            self._expected_frame = -1
            self._frame_completed.set()
        logger.debug("Frame synchronizer reset")

    @property
    def is_idle(self) -> bool:
        """是否空闲（没有正在处理的帧）"""
        return self._frame_completed.is_set()

    @property
    def expected_frame(self) -> int:
        """获取当前期望的帧序号"""
        return self._expected_frame
