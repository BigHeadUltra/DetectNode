"""
核心模块

包含算法接口定义、数据模型、播放控制器、累积管理器和帧同步器。
"""

from .accumulator import AccumulationManager
from .controller import PlaybackController, PlaybackState
from .interfaces import (
    AlgorithmState,
    DummyTrackingCore,
    TrackingCoreInterface,
    TrackingResult,
    TrackedObject,
)
from .models import (
    FrameCache,
    FrameData,
    Task,
    TaskResult,
)
from .synchronizer import FrameSynchronizer

__all__ = [
    # 累积管理器
    'AccumulationManager',
    # 播放控制器
    'PlaybackController',
    'PlaybackState',
    # 接口
    'AlgorithmState',
    'DummyTrackingCore',
    'TrackingCoreInterface',
    'TrackingResult',
    'TrackedObject',
    # 数据模型
    'FrameCache',
    'FrameData',
    'Task',
    'TaskResult',
    # 帧同步器
    'FrameSynchronizer',
]
