"""
PlaybackController 测试用例

测试播放控制器的核心功能：
1. 目录加载与文件列表管理
2. 播放状态控制（开始、暂停、停止）
3. 帧导航与跳转
4. 状态属性与进度计算
5. 回调通知机制
"""

import os
import sys
import tempfile
import pytest
from unittest.mock import MagicMock, patch

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加UI目录到路径
ui_dir = os.path.join(project_root, 'UI')
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

# 导入被测试的模块
from core.controller import PlaybackController, PlaybackState


@pytest.fixture
def temp_dir_with_pcd_files():
    """创建包含测试PCD文件的临时目录"""
    with tempfile.TemporaryDirectory() as temp_dir:
        # 创建10个模拟的PCD文件
        for i in range(10):
            filepath = os.path.join(temp_dir, f'frame_{i:04d}.pcd')
            with open(filepath, 'w') as f:
                f.write(f"PCD test file {i}")
        yield temp_dir


@pytest.fixture
def empty_temp_dir():
    """创建空的临时目录"""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield temp_dir


@pytest.fixture
def controller():
    """创建PlaybackController实例"""
    return PlaybackController()


class TestPlaybackControllerInitialization:
    """测试初始化状态"""

    def test_initial_state(self, controller):
        """测试初始状态正确"""
        assert controller.state == PlaybackState.IDLE
        assert not controller.is_playing
        assert not controller.is_paused
        assert controller.current_frame == 0
        assert controller.total_frames == 0
        assert controller.progress == 0.0

    def test_initial_mode(self, controller):
        """测试默认模式为preview"""
        assert controller.mode == 'preview'

    def test_initial_accumulate_enabled(self, controller):
        """测试默认累积模式为禁用"""
        assert not controller.accumulate_enabled


class TestDirectoryLoading:
    """测试目录加载功能"""

    def test_load_valid_directory(self, controller, temp_dir_with_pcd_files):
        """测试加载包含PCD文件的有效目录"""
        result = controller.load_directory(temp_dir_with_pcd_files)
        
        assert result is True
        assert controller.total_frames == 10
        assert controller.current_frame == 0
        assert controller.state == PlaybackState.IDLE

    def test_load_nonexistent_directory(self, controller):
        """测试加载不存在的目录"""
        result = controller.load_directory('/nonexistent/path/12345')
        
        assert result is False
        assert controller.total_frames == 0

    def test_load_empty_directory(self, controller, empty_temp_dir):
        """测试加载空目录"""
        result = controller.load_directory(empty_temp_dir)
        
        assert result is False
        assert controller.total_frames == 0

    def test_load_directory_with_non_pcd_files(self, controller, temp_dir_with_pcd_files):
        """测试目录中包含非PCD文件时只加载PCD文件"""
        # 添加非PCD文件
        non_pcd_file = os.path.join(temp_dir_with_pcd_files, 'readme.txt')
        with open(non_pcd_file, 'w') as f:
            f.write('This is not a PCD file')
        
        result = controller.load_directory(temp_dir_with_pcd_files)
        
        assert result is True
        assert controller.total_frames == 10  # 只计算.pcd文件

    def test_file_paths_are_absolute(self, controller, temp_dir_with_pcd_files):
        """测试加载的文件路径是绝对路径"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        for i in range(controller.total_frames):
            file_path = controller.get_file_path(i)
            assert os.path.isabs(file_path)
            assert file_path.endswith('.pcd')

    def test_files_are_sorted_naturally(self, controller, temp_dir_with_pcd_files):
        """测试文件按自然顺序排序"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        file_paths = [controller.get_file_path(i) for i in range(controller.total_frames)]
        file_names = [os.path.basename(p) for p in file_paths]
        
        # 验证顺序：frame_0000.pcd, frame_0001.pcd, ...
        for i in range(10):
            expected_name = f'frame_{i:04d}.pcd'
            assert file_names[i] == expected_name

    def test_get_file_path_invalid_frame(self, controller, temp_dir_with_pcd_files):
        """测试获取无效帧ID返回空字符串"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        # 测试负数帧ID
        assert controller.get_file_path(-1) == ""
        
        # 测试超出范围的帧ID
        assert controller.get_file_path(100) == ""


class TestPlaybackControls:
    """测试播放控制功能"""

    def test_start_playback_with_frames(self, controller, temp_dir_with_pcd_files):
        """测试有帧时开始播放"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.start_playback()
        
        assert controller.is_playing
        assert controller.state == PlaybackState.PLAYING

    def test_start_playback_without_frames(self, controller):
        """测试没有帧时开始播放"""
        controller.start_playback()
        
        assert not controller.is_playing
        assert controller.state == PlaybackState.IDLE

    def test_pause_playback(self, controller, temp_dir_with_pcd_files):
        """测试暂停播放"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.start_playback()
        controller.pause_playback()
        
        assert controller.is_paused
        assert controller.state == PlaybackState.PAUSED

    def test_pause_when_not_playing(self, controller, temp_dir_with_pcd_files):
        """测试非播放状态下暂停无效"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.pause_playback()
        
        assert controller.state == PlaybackState.IDLE

    def test_stop_playback(self, controller, temp_dir_with_pcd_files):
        """测试停止播放"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.start_playback()
        controller.stop_playback()
        
        assert not controller.is_playing
        assert not controller.is_paused
        assert controller.state == PlaybackState.IDLE

    def test_state_change_callback(self, controller, temp_dir_with_pcd_files):
        """测试状态变化回调被调用"""
        callback = MagicMock()
        controller.on_state_changed = callback
        
        controller.load_directory(temp_dir_with_pcd_files)
        controller.start_playback()
        controller.pause_playback()
        controller.stop_playback()
        
        # 验证回调被调用3次（播放、暂停、停止）
        assert callback.call_count == 3


class TestFrameNavigation:
    """测试帧导航功能"""

    def test_seek_to_valid_frame(self, controller, temp_dir_with_pcd_files):
        """测试跳转到有效帧"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(5)
        
        assert controller.current_frame == 5
        assert controller.state == PlaybackState.SEEKING

    def test_seek_to_negative_frame(self, controller, temp_dir_with_pcd_files):
        """测试跳转到负数帧（应被限制为0）"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(-10)
        
        assert controller.current_frame == 0

    def test_seek_to_beyond_last_frame(self, controller, temp_dir_with_pcd_files):
        """测试跳转到超出最后一帧（应被限制为最后一帧）"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(100)
        
        assert controller.current_frame == 9  # 最后一帧索引是9

    def test_backward_seek_detection(self, controller, temp_dir_with_pcd_files):
        """测试向后跳转检测"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        # 先跳转到第5帧
        controller.seek_to(5)
        assert not controller.is_seeking_backward
        
        # 向后跳转到第2帧
        controller.seek_to(2)
        assert controller.is_seeking_backward

    def test_advance_frame(self, controller, temp_dir_with_pcd_files):
        """测试前进到下一帧"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        # 从第0帧开始
        assert controller.current_frame == 0
        
        # 前进到第1帧
        result = controller.advance_frame()
        assert result is True
        assert controller.current_frame == 1

    def test_advance_frame_at_end(self, controller, temp_dir_with_pcd_files):
        """测试在最后一帧时前进"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(9)  # 最后一帧
        
        result = controller.advance_frame()
        assert result is False
        assert controller.current_frame == 9  # 仍然在最后一帧

    def test_reset(self, controller, temp_dir_with_pcd_files):
        """测试重置状态"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(5)
        controller.start_playback()
        
        controller.reset()
        
        assert controller.current_frame == 0
        assert controller.state == PlaybackState.IDLE
        assert not controller.is_seeking_backward

    def test_current_frame_setter(self, controller, temp_dir_with_pcd_files):
        """测试设置当前帧属性"""
        controller.load_directory(temp_dir_with_pcd_files)
        
        controller.current_frame = 3
        assert controller.current_frame == 3
        
        # 测试边界值
        controller.current_frame = -1
        assert controller.current_frame == 0
        
        controller.current_frame = 100
        assert controller.current_frame == 9


class TestProgressCalculation:
    """测试进度计算"""

    def test_progress_at_start(self, controller, temp_dir_with_pcd_files):
        """测试开始时的进度"""
        controller.load_directory(temp_dir_with_pcd_files)
        assert controller.progress == 0.0

    def test_progress_at_middle(self, controller, temp_dir_with_pcd_files):
        """测试中间位置的进度"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(4)  # 中间位置
        
        expected_progress = 4 / 9  # 9是最后一帧索引
        assert abs(controller.progress - expected_progress) < 1e-6

    def test_progress_at_end(self, controller, temp_dir_with_pcd_files):
        """测试结束时的进度"""
        controller.load_directory(temp_dir_with_pcd_files)
        controller.seek_to(9)  # 最后一帧
        
        assert abs(controller.progress - 1.0) < 1e-6

    def test_progress_with_single_frame(self, controller):
        """测试只有一帧时的进度"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # 创建单个PCD文件
            filepath = os.path.join(temp_dir, 'single.pcd')
            with open(filepath, 'w') as f:
                f.write('single frame')
            
            controller.load_directory(temp_dir)
            assert controller.progress == 0.0


class TestEdgeCases:
    """测试边界情况"""

    def test_load_directory_twice(self, controller, temp_dir_with_pcd_files):
        """测试加载两次目录"""
        controller.load_directory(temp_dir_with_pcd_files)
        first_total = controller.total_frames
        
        # 再次加载相同目录
        controller.load_directory(temp_dir_with_pcd_files)
        
        assert controller.total_frames == first_total
        assert controller.current_frame == 0

    def test_seek_without_loading(self, controller):
        """测试未加载目录时跳转"""
        controller.seek_to(5)
        assert controller.current_frame == 0  # 无法跳转，应保持0

    def test_advance_without_loading(self, controller):
        """测试未加载目录时前进"""
        result = controller.advance_frame()
        assert result is False
        assert controller.current_frame == 0

    def test_callback_exception_handling(self, controller, temp_dir_with_pcd_files):
        """测试回调异常会被传播"""
        def bad_callback(state):
            raise RuntimeError("Test exception")
        
        controller.on_state_changed = bad_callback
        controller.load_directory(temp_dir_with_pcd_files)
        
        # 开始播放会抛出异常
        with pytest.raises(RuntimeError, match="Test exception"):
            controller.start_playback()
        
        # 控制器状态应该仍然是IDLE（因为start_playback在调用回调前就设置了状态）
        # 实际上，start_playback先设置状态为PLAYING，然后调用回调
        # 所以状态应该是PLAYING，尽管回调抛出了异常
        assert controller.is_playing


if __name__ == '__main__':
    pytest.main([__file__, '-v'])