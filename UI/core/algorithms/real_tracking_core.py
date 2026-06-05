"""
Real跟踪算法实现

使用Main模块的DetectMainProcess实现完整的点云检测跟踪流程。
"""

import sys
import os
from typing import Dict, List, Optional, Any
import numpy as np

# 添加项目根目录和UI目录到路径（确保能找到cluster_binding和track_binding）
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

ui_dir = os.path.join(project_root, 'UI')
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

from core.interfaces import (
    TrackingCoreInterface,
    TrackingResult,
    TrackedObject,
    AlgorithmState
)
from utils.error_codes import log_error, log_info, log_debug, ErrorCodeManager


class RealTrackingCore(TrackingCoreInterface):
    """
    真实跟踪算法实现

    使用C++模块实现完整的聚类+航迹管理流程。
    如果C++模块不可用，初始化失败，返回错误状态。
    """

    def __init__(self,
                 eps: float = 2.0,
                 min_pts: int = 5,
                 csv_output_dir: str = "trackRptResult"):
        """
        初始化

        Args:
            eps: DBSCAN邻域半径
            min_pts: DBSCAN最小点数
            csv_output_dir: CSV输出目录
        """
        self._state = AlgorithmState.UNINITIALIZED
        self._process = None
        self._eps = eps
        self._min_pts = min_pts
        self._csv_output_dir = csv_output_dir

        # 轨迹数据缓存（用于UI显示）
        self._trajectory_buffer: Dict[int, List[tuple]] = {}  # uid -> [(x,y,z), ...]

        # 导入Main模块
        self._process_class = None
        try:
            from Main.mainprocess import DetectMainProcess
            self._process_class = DetectMainProcess
            log_info(ErrorCodeManager.MAIN_INIT_SUCCESS, "DetectMainProcess imported", "RealTrackingCore")
        except ImportError as e:
            log_error(
                ErrorCodeManager.CORE_IMPORT_FAILED,
                f"DetectMainProcess: {e}",
                "RealTrackingCore"
            )

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        """初始化算法"""
        # 如果无法导入DetectMainProcess，初始化失败
        if self._process_class is None:
            log_error(
                ErrorCodeManager.CORE_IMPORT_FAILED,
                "DetectMainProcess not available",
                "RealTrackingCore"
            )
            self._state = AlgorithmState.ERROR
            return False

        try:
            # 创建DetectMainProcess实例
            self._process = self._process_class(
                eps=self._eps,
                min_pts=self._min_pts,
                csv_output_dir=self._csv_output_dir,
                ui_callback=self._on_report_data
            )

            # 初始化
            success = self._process.initialize()

            if success:
                self._state = AlgorithmState.READY
                self._trajectory_buffer.clear()
                log_info(
                    ErrorCodeManager.MAIN_INIT_SUCCESS,
                    "RealTrackingCore initialized",
                    "RealTrackingCore"
                )
                return True
            else:
                log_error(
                    ErrorCodeManager.CORE_INIT_FAILED,
                    "initialize() returned False",
                    "RealTrackingCore"
                )
                self._state = AlgorithmState.ERROR
                return False

        except Exception as e:
            log_error(
                ErrorCodeManager.CORE_INIT_FAILED,
                str(e),
                "RealTrackingCore"
            )
            self._state = AlgorithmState.ERROR
            return False

    def _on_report_data(self, data_dict: Dict):
        """
        处理ReportData回调

        将上报数据添加到轨迹缓存中。
        """
        # 使用None作为默认值，避免与有效ID=0混淆
        track_id = data_dict.get('track_id', None)
        if track_id is None:
            return  # 无效ID，跳过处理
        
        x = data_dict.get('x', 0.0)
        y = data_dict.get('y', 0.0)
        z = data_dict.get('z', 0.0)
        frame_index = data_dict.get('frame_index', 0)

        if track_id not in self._trajectory_buffer:
            self._trajectory_buffer[track_id] = []

        self._trajectory_buffer[track_id].append((x, y, z))
        
        # 记录上报回调日志
        log_debug(
            ErrorCodeManager.TRACK_REPORT_RECEIVED,
            f"track_id={track_id}, frame_index={frame_index}, pos=({x:.2f}, {y:.2f}, {z:.2f}), trajectory_len={len(self._trajectory_buffer[track_id])}",
            "RealTrackingCore"
        )

    def process_frame(self,
                      frame_points: np.ndarray,
                      timestamp: float) -> TrackingResult:
        """处理单帧点云"""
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

        import time
        start_time = time.time()

        try:
            # 调用DetectMainProcess处理
            result = self._process.process_frame(frame_points, timestamp)

            if not result['success']:
                log_error(
                    ErrorCodeManager.CORE_PROCESS_FAILED,
                    result.get('error', 'Unknown error'),
                    "RealTrackingCore"
                )
                return TrackingResult(
                    frame_id=result.get('frame_count', 0),
                    objects=[],
                    timestamp=timestamp,
                    success=False,
                    error_message=result.get('error', 'Unknown error')
                )

            # 构建TrackedObject列表
            objects = []

            # 从report_data中提取当前帧的上报数据
            report_data = result.get('report_data', [])
            
            # 记录上报数据日志
            if report_data:
                log_debug(
                    ErrorCodeManager.MAIN_REPORT_DATA,
                    f"frame={result.get('frame_count', 0)}, report_count={len(report_data)}, track_ids={[d['track_id'] for d in report_data]}",
                    "RealTrackingCore"
                )
            else:
                log_debug(
                    ErrorCodeManager.MAIN_NO_REPORT_DATA,
                    f"frame={result.get('frame_count', 0)}",
                    "RealTrackingCore"
                )

            # 按track_id分组
            track_points = {}
            for data in report_data:
                tid = data['track_id']
                if tid not in track_points:
                    track_points[tid] = []
                track_points[tid].append((data['x'], data['y'], data['z']))

            # 为每个track创建TrackedObject
            for tid, points_list in track_points.items():
                points_array = np.array(points_list)
                center = tuple(np.mean(points_array, axis=0))

                # 获取完整轨迹（包含历史）
                trajectory = self._trajectory_buffer.get(tid, [])
                if len(trajectory) > 1:
                    # 计算速度
                    velocity = (
                        trajectory[-1][0] - trajectory[-2][0],
                        trajectory[-1][1] - trajectory[-2][1],
                        trajectory[-1][2] - trajectory[-2][2]
                    )
                else:
                    velocity = None

                # 防御性编程：获取frame_index，report_data为空时使用默认值
                frame_index = 0
                if report_data:
                    frame_index = report_data[0].get('frame_index', 0)
                
                objects.append(TrackedObject(
                    uid=tid,
                    points=points_array,
                    center=center,
                    velocity=velocity,
                    metadata={
                        'frame_index': frame_index,
                        'trajectory_length': len(trajectory),
                        'trajectory': trajectory
                    }
                ))

            elapsed = (time.time() - start_time) * 1000

            return TrackingResult(
                frame_id=result.get('frame_count', 0),
                objects=objects,
                timestamp=timestamp,
                processing_time=elapsed,
                success=True,
                metadata={
                    'centroids': result.get('centroids', np.array([])),
                    'labels': result.get('labels', np.array([], dtype=np.int32))
                }
            )

        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            log_error(
                ErrorCodeManager.CORE_PROCESS_FAILED,
                str(e),
                "RealTrackingCore"
            )
            return TrackingResult(
                frame_id=self._process.frame_count if self._process else 0,
                objects=[],
                timestamp=timestamp,
                processing_time=elapsed,
                success=False,
                error_message=str(e)
            )

    def reset(self) -> None:
        """重置算法状态"""
        if self._process:
            self._process.reset()
        self._trajectory_buffer.clear()
        self._state = AlgorithmState.READY

    def get_state(self) -> AlgorithmState:
        """获取算法状态"""
        return self._state

    def shutdown(self) -> None:
        """关闭并释放资源"""
        if self._process:
            self._process.shutdown()
        self._state = AlgorithmState.STOPPED

    def get_info(self) -> Dict[str, Any]:
        """获取算法信息"""
        info = {
            'name': 'RealTrackingCore',
            'version': '1.0.0',
            'description': 'Full tracking pipeline with DBSCAN + TrackManager',
            'eps': self._eps,
            'min_pts': self._min_pts
        }
        return info

    def get_trajectory_buffer(self) -> Dict[int, List[tuple]]:
        """获取轨迹缓存（用于UI显示）"""
        return dict(self._trajectory_buffer)
