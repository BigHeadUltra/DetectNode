"""
主流程编排模块

参考 main.md 第4.1节，实现 DetectMainProcess 类，
编排 Cluster → TrackLifeMng → TrackRpt 完整链路。
"""

import sys
import os
import logging

# 日志配置（必须在模块导入前定义）
logger = logging.getLogger('DetectMainProcess')
logger.setLevel(logging.DEBUG)

# 控制台 Handler
if not logger.handlers:
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

# 添加UI目录到路径（确保能找到cluster_binding和track_binding）
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ui_dir = os.path.join(project_root, 'UI')
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

# 调试：记录路径信息
logger.debug(f"__file__ = {__file__}")
logger.debug(f"project_root = {project_root}")
logger.debug(f"ui_dir = {ui_dir}")

import numpy as np
from typing import Dict, List, Optional, Any, Callable
import time

# C++扩展模块导入（必须在open3d之前）
try:
    import cluster_binding
    CLUSTER_AVAILABLE = True
    logger.info("cluster_binding imported OK")
except ImportError as e:
    CLUSTER_AVAILABLE = False
    logger.error(f"cluster_binding import failed: {e}")

try:
    import track_binding
    TRACK_AVAILABLE = True
    logger.info("track_binding imported OK")
except ImportError as e:
    TRACK_AVAILABLE = False
    logger.error(f"track_binding import failed: {e}")


class DetectMainProcess:
    """
    点云检测跟踪主流程

    职责：
    1. 管理 DBSCAN + TrackManager + ReportManager 实例
    2. 实现完整的处理链路：点云 → 聚类 → 航迹管理 → 上报
    3. 提供生命周期管理（initialize/reset/shutdown）
    """

    def __init__(self,
                 eps: float = 2.0,
                 min_pts: int = 5,
                 csv_output_dir: str = "trackRptResult",
                 ui_callback: Optional[Callable] = None):
        """
        初始化检测主流程

        Args:
            eps: DBSCAN邻域半径（米）
            min_pts: DBSCAN最小邻域点数
            csv_output_dir: CSV输出目录
            ui_callback: UI回调函数（可选）
        """
        self._eps = eps
        self._min_pts = min_pts
        self._csv_output_dir = csv_output_dir
        self._ui_callback = ui_callback

        # 组件实例
        self._dbscan = None
        self._track_manager = None
        self._report_manager = None

        # 状态
        self._initialized = False
        self._frame_count = 0

        # 上报数据缓存（用于UI显示）
        self._report_data_buffer: List[Dict] = []

    def initialize(self) -> bool:
        """
        初始化所有组件

        Returns:
            是否初始化成功
        """
        try:
            # 检查依赖
            if not CLUSTER_AVAILABLE:
                logger.error("cluster_binding not available")
                raise ImportError("cluster_binding not available")
            logger.info("cluster_binding available: OK")
            
            if not TRACK_AVAILABLE:
                logger.error("track_binding not available")
                raise ImportError("track_binding not available")
            logger.info("track_binding available: OK")

            # 1. 创建DBSCAN实例
            logger.info(f"Creating DBSCAN(eps={self._eps}, min_pts={self._min_pts})...")
            self._dbscan = cluster_binding.DBSCAN(
                eps=self._eps,
                min_pts=self._min_pts
            )
            logger.info("DBSCAN created: OK")

            # 2. 创建输出目录
            os.makedirs(self._csv_output_dir, exist_ok=True)
            logger.info(f"Output directory created: {self._csv_output_dir}")
            
            # 生成带日期的文件名
            base_filename = "tracks.csv"
            dated_filename = track_binding.ReportManager.generate_dated_filename(base_filename)
            csv_path = os.path.join(self._csv_output_dir, dated_filename)

            # 3. 创建ReportManager
            logger.info(f"Creating ReportManager({csv_path})...")
            self._report_manager = track_binding.ReportManager(csv_path)
            logger.info("ReportManager created: OK")

            # 4. 注册UI回调
            if self._ui_callback:
                def callback_wrapper(data_dict):
                    self._report_data_buffer.append(data_dict)
                    if self._ui_callback:
                        self._ui_callback(data_dict)

                self._report_manager.set_ui_callback(callback_wrapper)
                logger.info("UI callback registered: OK")

            # 5. 创建TrackManager
            logger.info("Creating TrackManager...")
            self._track_manager = track_binding.TrackManager(
                report_mgr=self._report_manager
            )
            logger.info("TrackManager created: OK")

            self._initialized = True
            self._frame_count = 0
            
            logger.info("Initialization completed successfully!")
            return True

        except Exception as e:
            logger.error(f"Initialization failed: {type(e).__name__}: {e}", exc_info=True)
            self._initialized = False
            return False

    def process_frame(self,
                      frame_points: np.ndarray,
                      timestamp: float) -> Dict[str, Any]:
        """
        处理单帧点云数据

        Args:
            frame_points: 输入点云 (N, 3)
            timestamp: 时间戳（秒）

        Returns:
            包含聚类中心和上报数据的字典
        """
        if not self._initialized:
            return {
                'success': False,
                'error': 'Not initialized',
                'centroids': np.array([]),
                'report_data': []
            }

        start_time = time.time()

        try:
            # 清空本帧的上报数据缓存
            self._report_data_buffer.clear()

            # Step 1: DBSCAN聚类
            if len(frame_points) == 0:
                centroids = np.array([])
                labels = np.array([])
            else:
                input_points = np.ascontiguousarray(
                    frame_points, dtype=np.float64
                )
                labels, centroids = self._dbscan.run_full(input_points)

            # Step 2: TrackManager处理（如果有检测结果）
            # 防御性编程：验证timestamp有效性
            if not np.isfinite(timestamp):
                timestamp = 0.0
            timestamp_ms = int(timestamp * 1000)

            # 使用.size判断数组是否有元素，避免len()对ndarray的歧义
            if centroids.size > 0:
                # 将centroids转换为numpy数组
                centroids_array = np.ascontiguousarray(
                    centroids, dtype=np.float64
                )
                self._track_manager.process_frame(
                    centroids_array,
                    timestamp_ms
                )

            # Step 3: 收集结果
            elapsed = (time.time() - start_time) * 1000
            self._frame_count += 1

            return {
                'success': True,
                'centroids': centroids,
                'labels': labels,
                'report_data': list(self._report_data_buffer),
                'active_tracks': self._track_manager.get_active_track_count(),
                'processing_time': elapsed,
                'frame_count': self._frame_count
            }

        except Exception as e:
            logger.error(f"Processing error: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'centroids': np.array([]),
                'report_data': []
            }

    def reset(self) -> None:
        """重置状态（调用管理器的reset方法）"""
        if self._track_manager is not None:
            # 调用TrackManager的reset方法
            self._track_manager.reset()

        if self._report_manager is not None:
            # 调用ReportManager的reset方法（空函数）
            self._report_manager.reset()

        self._frame_count = 0
        self._report_data_buffer.clear()

    def shutdown(self) -> None:
        """释放资源"""
        self._track_manager = None
        self._report_manager = None
        self._dbscan = None
        self._initialized = False

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @property
    def frame_count(self) -> int:
        return self._frame_count

    def get_report_data_buffer(self) -> List[Dict]:
        """获取当前缓存的上报数据"""
        return list(self._report_data_buffer)
