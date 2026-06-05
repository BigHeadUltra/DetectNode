"""
RealTrackingCore 测试用例

测试真实跟踪算法核心的功能：
1. 初始化与状态管理
2. 帧处理流程
3. 轨迹数据缓存
4. 错误处理
"""

import os
import sys
import pytest
import numpy as np
from unittest.mock import MagicMock, patch, PropertyMock

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加UI目录到路径
ui_dir = os.path.join(project_root, 'UI')
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

# 导入被测试的模块
from core.algorithms.real_tracking_core import RealTrackingCore
from core.interfaces import AlgorithmState, TrackingResult, TrackedObject


@pytest.fixture
def mock_detect_main_process():
    """模拟DetectMainProcess类"""
    with patch('Main.mainprocess.DetectMainProcess') as mock:
        # 设置模拟实例
        mock_instance = MagicMock()
        mock.return_value = mock_instance
        
        # 设置初始化成功
        mock_instance.initialize.return_value = True
        
        # 设置process_frame返回值
        mock_instance.process_frame.return_value = {
            'success': True,
            'centroids': np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]),
            'labels': np.array([0, 0, 1, 1]),
            'report_data': [
                {'track_id': 1, 'x': 1.0, 'y': 2.0, 'z': 3.0, 'frame_index': 0},
                {'track_id': 2, 'x': 4.0, 'y': 5.0, 'z': 6.0, 'frame_index': 0}
            ],
            'active_tracks': 2,
            'processing_time': 10.5,
            'frame_count': 1
        }
        
        # 设置属性
        mock_instance.frame_count = 1
        
        yield mock


@pytest.fixture
def sample_points():
    """创建示例点云数据"""
    return np.random.rand(100, 3).astype(np.float64)


@pytest.fixture
def tracking_core():
    """创建RealTrackingCore实例"""
    return RealTrackingCore(eps=2.0, min_pts=5, csv_output_dir="test_output")


class TestRealTrackingCoreInitialization:
    """测试初始化功能"""

    def test_initial_state(self, tracking_core):
        """测试初始状态正确"""
        assert tracking_core.get_state() == AlgorithmState.UNINITIALIZED
        assert tracking_core._process is None
        assert tracking_core._eps == 2.0
        assert tracking_core._min_pts == 5
        assert tracking_core._csv_output_dir == "test_output"

    def test_initialize_with_mock_success(self, tracking_core, mock_detect_main_process):
        """测试使用模拟对象初始化成功"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            result = tracking_core.initialize()
            
            assert result is True
            assert tracking_core.get_state() == AlgorithmState.READY

    def test_initialize_with_import_failure(self, tracking_core):
        """测试导入失败时初始化返回False"""
        # 模拟导入失败（_process_class 为 None）
        tracking_core._process_class = None
        
        result = tracking_core.initialize()
        
        assert result is False
        assert tracking_core.get_state() == AlgorithmState.ERROR

    def test_initialize_with_process_failure(self, tracking_core, mock_detect_main_process):
        """测试进程初始化失败时返回False"""
        # 设置进程初始化失败
        mock_detect_main_process.return_value.initialize.return_value = False
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            result = tracking_core.initialize()
            
            assert result is False
            assert tracking_core.get_state() == AlgorithmState.ERROR

    def test_initialize_with_exception(self, tracking_core, mock_detect_main_process):
        """测试初始化异常时返回False"""
        # 设置进程初始化抛出异常
        mock_detect_main_process.return_value.initialize.side_effect = Exception("Test error")
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            result = tracking_core.initialize()
            
            assert result is False
            assert tracking_core.get_state() == AlgorithmState.ERROR


class TestFrameProcessing:
    """测试帧处理功能"""

    def test_process_frame_success(self, tracking_core, mock_detect_main_process, sample_points):
        """测试成功处理帧"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            result = tracking_core.process_frame(sample_points, 0.0)
            
            assert isinstance(result, TrackingResult)
            assert result.success is True
            assert result.timestamp == 0.0
            assert len(result.objects) > 0

    def test_process_frame_failure(self, tracking_core, mock_detect_main_process, sample_points):
        """测试处理帧失败"""
        # 设置process_frame返回失败
        mock_detect_main_process.return_value.process_frame.return_value = {
            'success': False,
            'error': 'Test error',
            'centroids': np.array([]),
            'labels': np.array([]),
            'report_data': [],
            'active_tracks': 0,
            'processing_time': 0.0,
            'frame_count': 1
        }
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            result = tracking_core.process_frame(sample_points, 0.0)
            
            assert result.success is False
            assert 'Test error' in result.error_message

    def test_process_frame_not_initialized(self, tracking_core, sample_points):
        """测试未初始化时处理帧"""
        result = tracking_core.process_frame(sample_points, 0.0)
        
        assert result.success is False

    def test_process_frame_exception(self, tracking_core, mock_detect_main_process, sample_points):
        """测试处理帧时发生异常"""
        # 设置process_frame抛出异常
        mock_detect_main_process.return_value.process_frame.side_effect = Exception("Test error")
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            result = tracking_core.process_frame(sample_points, 0.0)
            
            assert result.success is False
            assert 'Test error' in result.error_message


class TestTrajectoryBuffer:
    """测试轨迹数据缓存"""

    def test_trajectory_buffer_initialization(self, tracking_core):
        """测试轨迹缓冲区初始化"""
        assert tracking_core._trajectory_buffer == {}

    def test_trajectory_buffer_update(self, tracking_core, mock_detect_main_process, sample_points):
        """测试轨迹缓冲区更新"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 处理帧
            tracking_core.process_frame(sample_points, 0.0)
            
            # 验证轨迹缓冲区被更新
            assert len(tracking_core._trajectory_buffer) > 0

    def test_get_trajectory_buffer(self, tracking_core, mock_detect_main_process, sample_points):
        """测试获取轨迹缓冲区"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 处理帧
            tracking_core.process_frame(sample_points, 0.0)
            
            # 获取轨迹缓冲区
            buffer = tracking_core.get_trajectory_buffer()
            
            assert isinstance(buffer, dict)
            assert len(buffer) > 0

    def test_trajectory_buffer_cleared_on_reset(self, tracking_core, mock_detect_main_process, sample_points):
        """测试重置时清空轨迹缓冲区"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 处理帧
            tracking_core.process_frame(sample_points, 0.0)
            assert len(tracking_core._trajectory_buffer) > 0
            
            # 重置
            tracking_core.reset()
            
            assert len(tracking_core._trajectory_buffer) == 0

    def test_on_report_data_callback(self, tracking_core):
        """测试上报数据回调"""
        # 模拟上报数据
        data_dict = {
            'track_id': 1,
            'x': 1.0,
            'y': 2.0,
            'z': 3.0,
            'frame_index': 0
        }
        
        # 调用回调
        tracking_core._on_report_data(data_dict)
        
        # 验证轨迹缓冲区被更新
        assert 1 in tracking_core._trajectory_buffer
        assert len(tracking_core._trajectory_buffer[1]) == 1
        assert tracking_core._trajectory_buffer[1][0] == (1.0, 2.0, 3.0)

    def test_on_report_data_multiple_points(self, tracking_core):
        """测试多点上报数据"""
        # 添加多个点到同一轨迹
        for i in range(5):
            data_dict = {
                'track_id': 1,
                'x': float(i),
                'y': float(i * 2),
                'z': float(i * 3),
                'frame_index': i
            }
            tracking_core._on_report_data(data_dict)
        
        # 验证轨迹点数量
        assert len(tracking_core._trajectory_buffer[1]) == 5
        
        # 验证轨迹点顺序
        for i in range(5):
            expected_point = (float(i), float(i * 2), float(i * 3))
            assert tracking_core._trajectory_buffer[1][i] == expected_point


class TestStateManagement:
    """测试状态管理"""

    def test_get_state(self, tracking_core):
        """测试获取状态"""
        assert tracking_core.get_state() == AlgorithmState.UNINITIALIZED

    def test_state_after_initialization(self, tracking_core, mock_detect_main_process):
        """测试初始化后的状态"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            assert tracking_core.get_state() == AlgorithmState.READY

    def test_state_after_reset(self, tracking_core, mock_detect_main_process):
        """测试重置后的状态"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            tracking_core.reset()
            assert tracking_core.get_state() == AlgorithmState.READY

    def test_state_after_shutdown(self, tracking_core, mock_detect_main_process):
        """测试关闭后的状态"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            tracking_core.shutdown()
            assert tracking_core.get_state() == AlgorithmState.STOPPED


class TestResourceManagement:
    """测试资源管理"""

    def test_reset(self, tracking_core, mock_detect_main_process, sample_points):
        """测试重置功能"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 处理帧
            tracking_core.process_frame(sample_points, 0.0)
            
            # 重置
            tracking_core.reset()
            
            # 验证状态被重置
            assert tracking_core.get_state() == AlgorithmState.READY
            assert len(tracking_core._trajectory_buffer) == 0
            
            # 验证可以继续处理帧
            result = tracking_core.process_frame(sample_points, 1.0)
            assert result.success is True

    def test_shutdown(self, tracking_core, mock_detect_main_process):
        """测试关闭功能"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 关闭
            tracking_core.shutdown()
            
            # 验证状态
            assert tracking_core.get_state() == AlgorithmState.STOPPED
            
            # 验证进程被关闭
            mock_detect_main_process.return_value.shutdown.assert_called_once()


class TestAlgorithmInfo:
    """测试算法信息"""

    def test_get_info(self, tracking_core):
        """测试获取算法信息"""
        info = tracking_core.get_info()
        
        assert isinstance(info, dict)
        assert info['name'] == 'RealTrackingCore'
        assert info['version'] == '1.0.0'
        assert 'description' in info
        assert info['eps'] == 2.0
        assert info['min_pts'] == 5


class TestEdgeCases:
    """测试边界情况"""

    def test_process_empty_points(self, tracking_core, mock_detect_main_process):
        """测试处理空点云"""
        empty_points = np.array([], dtype=np.float64).reshape(0, 3)
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            result = tracking_core.process_frame(empty_points, 0.0)
            
            # 应该成功处理（可能返回空结果）
            assert isinstance(result, TrackingResult)

    def test_process_large_points(self, tracking_core, mock_detect_main_process):
        """测试处理大型点云"""
        large_points = np.random.rand(100000, 3).astype(np.float64)
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            result = tracking_core.process_frame(large_points, 0.0)
            
            # 应该成功处理
            assert isinstance(result, TrackingResult)

    def test_multiple_initializations(self, tracking_core, mock_detect_main_process):
        """测试多次初始化"""
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            # 第一次初始化
            result1 = tracking_core.initialize()
            assert result1 is True
            
            # 第二次初始化（应该先关闭再初始化）
            result2 = tracking_core.initialize()
            assert result2 is True

    def test_concurrent_access(self, tracking_core, mock_detect_main_process, sample_points):
        """测试并发访问（简单测试）"""
        import threading
        
        with patch('core.algorithms.real_tracking_core.DetectMainProcess', mock_detect_main_process):
            tracking_core.initialize()
            
            # 创建多个线程同时处理帧
            threads = []
            for i in range(5):
                thread = threading.Thread(
                    target=tracking_core.process_frame,
                    args=(sample_points, float(i))
                )
                threads.append(thread)
                thread.start()
            
            # 等待所有线程完成
            for thread in threads:
                thread.join()
            
            # 验证没有崩溃
            assert tracking_core.get_state() == AlgorithmState.READY


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
