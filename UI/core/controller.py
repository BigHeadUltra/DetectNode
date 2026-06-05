"""
播放控制器模块

参考 ui.md 第4.4节，管理播放状态和帧序列。
设计为纯逻辑类（不继承 Qt 类），便于测试和维护。
"""

import os
from enum import Enum
from typing import Callable, List, Optional

from utils.logger import logger


class PlaybackState(Enum):
    """播放状态枚举"""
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
        self._file_list: List[str] = []  # 排序后的文件路径列表

        # 设置
        self.mode = 'preview'  # 'preview' or 'play'
        self.accumulate_enabled = False
        self.is_seeking_backward = False

        # 回调（由 MainWindow 设置）
        self.on_frame_request: Optional[Callable[[int], None]] = None
        self.on_state_changed: Optional[Callable[[PlaybackState], None]] = None

    # ========== 目录管理 ==========

    def load_directory(self, dir_path: str) -> bool:
        """
        加载点云文件目录

        流程：
        1. 扫描目录下所有 .pcd 文件
        2. 使用 natsort 自然排序
        3. 重置播放状态

        Args:
            dir_path: 目录路径

        Returns:
            是否成功加载
        """
        if not os.path.isdir(dir_path):
            logger.error(f"Directory not found: {dir_path}")
            return False

        # 扫描文件
        files = [
            os.path.join(dir_path, f)
            for f in os.listdir(dir_path)
            if f.lower().endswith('.pcd')
        ]

        if not files:
            logger.warning(f"No PCD files found in: {dir_path}")
            return False

        # 自然排序
        try:
            from natsort import natsorted
            self._file_list = natsorted(files)
        except ImportError:
            # 如果没有natsort，使用普通排序
            logger.warning("natsort not available, using standard sort")
            self._file_list = sorted(files)
        self._total_frames = len(self._file_list)

        # 重置状态
        self.reset()

        logger.info(f"Loaded {self._total_frames} frames from: {dir_path}")
        return True

    def get_file_path(self, frame_id: int) -> str:
        """
        获取指定帧的文件路径

        Args:
            frame_id: 帧序号

        Returns:
            文件路径，如果无效则返回空字符串
        """
        if 0 <= frame_id < self._total_frames:
            return self._file_list[frame_id]
        return ""

    # ========== 播放控制 ==========

    def start_playback(self):
        """开始播放"""
        if self._total_frames == 0:
            logger.warning("No frames loaded, cannot start playback")
            return

        self._state = PlaybackState.PLAYING
        self._notify_state_change()
        logger.info(f"Playback started at frame {self._current_frame}")

    def pause_playback(self):
        """暂停播放"""
        if self._state == PlaybackState.PLAYING:
            self._state = PlaybackState.PAUSED
            self._notify_state_change()
            logger.info(f"Playback paused at frame {self._current_frame}")

    def stop_playback(self):
        """停止播放"""
        self._state = PlaybackState.IDLE
        self._notify_state_change()
        logger.info("Playback stopped")

    def seek_to(self, frame_id: int):
        """
        跳转到指定帧

        特殊处理：
        - 向后跳转时标记 is_seeking_backward=True
        - 如果启用累积模式，触发重建累积逻辑

        Args:
            frame_id: 目标帧序号
        """
        # 防御性编程：无帧时直接返回
        if self._total_frames == 0:
            return
        
        old_frame = self._current_frame

        self._current_frame = max(0, min(frame_id, self._total_frames - 1))
        self._state = PlaybackState.SEEKING

        # 检测向后跳转
        if self._current_frame < old_frame:
            self.is_seeking_backward = True
            logger.debug(f"Backward seek detected: {old_frame} -> {self._current_frame}")
        else:
            self.is_seeking_backward = False

        self._notify_state_change()
        logger.debug(f"Seek to frame {self._current_frame}")

    def advance_frame(self) -> bool:
        """
        前进到下一帧

        Returns:
            是否成功前进（未到达最后一帧）
        """
        if self._current_frame < self._total_frames - 1:
            self._current_frame += 1
            return True
        return False

    def reset(self):
        """重置所有状态"""
        self._current_frame = 0
        self._state = PlaybackState.IDLE
        self.is_seeking_backward = False
        logger.debug("Playback controller reset")

    # ========== 属性访问 ==========

    @property
    def state(self) -> PlaybackState:
        """获取当前播放状态"""
        return self._state

    @property
    def is_playing(self) -> bool:
        """是否正在播放"""
        return self._state == PlaybackState.PLAYING

    @property
    def is_paused(self) -> bool:
        """是否已暂停"""
        return self._state == PlaybackState.PAUSED

    @property
    def current_frame(self) -> int:
        """获取当前帧序号"""
        return self._current_frame

    @current_frame.setter
    def current_frame(self, value: int):
        """设置当前帧序号"""
        # 防御性编程：无帧时直接返回
        if self._total_frames == 0:
            self._current_frame = 0
            return
        self._current_frame = max(0, min(value, self._total_frames - 1))

    @property
    def total_frames(self) -> int:
        """获取总帧数"""
        return self._total_frames

    @property
    def progress(self) -> float:
        """获取播放进度（0.0 - 1.0）"""
        if self._total_frames <= 1:
            return 0.0
        return self._current_frame / (self._total_frames - 1)

    # ========== 内部方法 ==========

    def _notify_state_change(self):
        """通知状态变化"""
        if self.on_state_changed:
            self.on_state_changed(self._state)
