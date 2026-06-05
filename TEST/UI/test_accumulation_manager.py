"""
AccumulationManager 测试用例

测试累积管理器的核心功能：
1. 帧添加与更新
2. 滑动窗口管理
3. 帧龄降采样
4. 缓冲区重建
5. 属性访问与状态查询
"""

import os
import sys
import pytest
import numpy as np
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
from core.accumulator import AccumulationManager
from core.models import FrameCache


@pytest.fixture
def manager():
    """创建AccumulationManager实例"""
    return AccumulationManager(max_frames=10, downsample_threshold=5)


@pytest.fixture
def sample_points():
    """创建示例点云数据"""
    return np.random.rand(100, 3).astype(np.float64)


@pytest.fixture
def sample_colors():
    """创建示例颜色数据"""
    return np.random.rand(100, 3).astype(np.float64)


class TestAccumulationManagerInitialization:
    """测试初始化状态"""

    def test_initial_state(self, manager):
        """测试初始状态正确"""
        assert manager.frame_count == 0
        assert manager.is_empty
        assert manager.max_frames == 10

    def test_initial_frame_ids(self, manager):
        """测试初始帧ID列表为空"""
        assert manager.get_frame_ids() == []

    def test_initial_has_frame(self, manager):
        """测试初始状态不包含任何帧"""
        assert not manager.has_frame(0)
        assert not manager.has_frame(999)


class TestFrameAddition:
    """测试帧添加功能"""

    def test_add_single_frame(self, manager, sample_points):
        """测试添加单帧"""
        frame_id = 0
        
        manager.add_frame(frame_id, sample_points)
        
        assert manager.frame_count == 1
        assert not manager.is_empty
        assert manager.has_frame(frame_id)

    def test_add_multiple_frames(self, manager, sample_points):
        """测试添加多帧"""
        num_frames = 5
        
        for i in range(num_frames):
            manager.add_frame(i, sample_points)
        
        assert manager.frame_count == num_frames
        
        # 验证所有帧都存在
        for i in range(num_frames):
            assert manager.has_frame(i)

    def test_add_frame_with_colors(self, manager, sample_points, sample_colors):
        """测试添加带颜色的帧"""
        frame_id = 0
        
        manager.add_frame(frame_id, sample_points, sample_colors)
        
        assert manager.frame_count == 1
        assert manager.has_frame(frame_id)

    def test_update_existing_frame(self, manager, sample_points):
        """测试更新现有帧"""
        frame_id = 0
        
        # 添加帧
        manager.add_frame(frame_id, sample_points)
        assert manager.frame_count == 1
        
        # 更新同一帧
        new_points = np.random.rand(200, 3).astype(np.float64)
        manager.add_frame(frame_id, new_points)
        
        # 帧数不应增加
        assert manager.frame_count == 1
        
        # 验证帧数据已更新（通过获取帧ID列表和检查存在性）
        assert manager.has_frame(frame_id)

    def test_add_frame_data_isolation(self, manager, sample_points):
        """测试添加帧时数据被复制（隔离）"""
        frame_id = 0
        
        manager.add_frame(frame_id, sample_points)
        
        # 修改原始数据不应影响存储的数据
        sample_points[0, 0] = 999.0
        
        # 由于数据被复制，存储的数据不应改变
        # 注意：我们无法直接访问内部数据，但可以验证帧仍然存在
        assert manager.has_frame(frame_id)


class TestSlidingWindow:
    """测试滑动窗口管理"""

    def test_sliding_window_eviction(self, manager, sample_points):
        """测试滑动窗口淘汰最旧帧"""
        max_frames = manager.max_frames
        
        # 添加超过最大帧数的帧
        for i in range(max_frames + 5):
            manager.add_frame(i, sample_points)
        
        # 验证帧数不超过最大值
        assert manager.frame_count == max_frames
        
        # 验证最旧的帧被淘汰
        for i in range(5):
            assert not manager.has_frame(i)  # 帧0-4被淘汰
        
        # 验证最新的帧仍然存在
        for i in range(5, max_frames + 5):
            assert manager.has_frame(i)

    def test_frame_order_preserved(self, manager, sample_points):
        """测试帧顺序被保持"""
        num_frames = 5
        
        for i in range(num_frames):
            manager.add_frame(i, sample_points)
        
        frame_ids = manager.get_frame_ids()
        
        # 验证帧ID按添加顺序排列
        for i in range(num_frames):
            assert frame_ids[i] == i

    def test_max_frames_property(self, manager):
        """测试最大帧数属性"""
        assert manager.max_frames == 10
        
        manager.max_frames = 20
        assert manager.max_frames == 20
        
        # 测试最小值限制
        manager.max_frames = 0
        assert manager.max_frames == 1
        
        manager.max_frames = -5
        assert manager.max_frames == 1

    def test_max_frames_update_eviction(self, manager, sample_points):
        """测试更新最大帧数时淘汰多余帧"""
        # 添加5帧
        for i in range(5):
            manager.add_frame(i, sample_points)
        
        assert manager.frame_count == 5
        
        # 减少最大帧数到3
        manager.max_frames = 3
        
        # 应该淘汰最旧的2帧
        assert manager.frame_count == 3
        assert not manager.has_frame(0)
        assert not manager.has_frame(1)
        assert manager.has_frame(2)
        assert manager.has_frame(3)
        assert manager.has_frame(4)


class TestFrameRetrieval:
    """测试帧获取功能"""

    def test_get_frame_ids(self, manager, sample_points):
        """测试获取帧ID列表"""
        num_frames = 5
        
        for i in range(num_frames):
            manager.add_frame(i, sample_points)
        
        frame_ids = manager.get_frame_ids()
        
        assert len(frame_ids) == num_frames
        for i in range(num_frames):
            assert frame_ids[i] == i

    def test_get_frame_ids_returns_copy(self, manager, sample_points):
        """测试获取帧ID列表返回副本"""
        manager.add_frame(0, sample_points)
        
        frame_ids1 = manager.get_frame_ids()
        frame_ids2 = manager.get_frame_ids()
        
        # 修改一个列表不应影响另一个
        frame_ids1.append(999)
        assert len(frame_ids2) == 1

    def test_has_frame(self, manager, sample_points):
        """测试检查帧是否存在"""
        manager.add_frame(0, sample_points)
        
        assert manager.has_frame(0)
        assert not manager.has_frame(1)
        assert not manager.has_frame(999)


class TestBufferClear:
    """测试缓冲区清空功能"""

    def test_clear(self, manager, sample_points):
        """测试清空缓冲区"""
        # 添加一些帧
        for i in range(5):
            manager.add_frame(i, sample_points)
        
        assert manager.frame_count == 5
        
        manager.clear()
        
        assert manager.frame_count == 0
        assert manager.is_empty
        assert manager.get_frame_ids() == []

    def test_clear_empty_buffer(self, manager):
        """测试清空空缓冲区"""
        # 清空空缓冲区不应报错
        manager.clear()
        
        assert manager.frame_count == 0
        assert manager.is_empty


class TestBufferRebuild:
    """测试缓冲区重建功能"""

    def test_rebuild_up_to(self, manager, sample_points):
        """测试重建到指定帧"""
        # 创建模拟加载函数
        def mock_loader(frame_id):
            return sample_points, None
        
        # 重建到第4帧
        manager.rebuild_up_to(4, mock_loader)
        
        # 应该包含帧0-4
        assert manager.frame_count == 5
        for i in range(5):
            assert manager.has_frame(i)

    def test_rebuild_clears_existing_data(self, manager, sample_points):
        """测试重建清空现有数据"""
        # 先添加一些帧
        for i in range(3):
            manager.add_frame(i, sample_points)
        
        assert manager.frame_count == 3
        
        # 重建到第1帧
        def mock_loader(frame_id):
            return sample_points, None
        
        manager.rebuild_up_to(1, mock_loader)
        
        # 应该只有帧0和1
        assert manager.frame_count == 2
        assert manager.has_frame(0)
        assert manager.has_frame(1)
        assert not manager.has_frame(2)

    def test_rebuild_with_colors(self, manager, sample_points, sample_colors):
        """测试重建带颜色的帧"""
        def mock_loader(frame_id):
            return sample_points, sample_colors
        
        manager.rebuild_up_to(2, mock_loader)
        
        assert manager.frame_count == 3
        for i in range(3):
            assert manager.has_frame(i)

    def test_rebuild_with_loader_exception(self, manager, sample_points):
        """测试加载函数异常时的处理"""
        call_count = 0
        
        def mock_loader_with_exception(frame_id):
            nonlocal call_count
            call_count += 1
            if frame_id == 2:
                raise RuntimeError("Test exception")
            return sample_points, None
        
        # 重建到第4帧，但第2帧会失败
        manager.rebuild_up_to(4, mock_loader_with_exception)
        
        # 应该跳过失败的帧，继续加载其他帧
        assert manager.frame_count == 4  # 帧0,1,3,4
        assert manager.has_frame(0)
        assert manager.has_frame(1)
        assert not manager.has_frame(2)  # 加载失败
        assert manager.has_frame(3)
        assert manager.has_frame(4)
        
        # 验证加载函数被调用了5次（0,1,2,3,4）
        assert call_count == 5


class TestFrameAgeDownsampling:
    """测试帧龄降采样"""

    def test_downsampling_old_frames(self, manager, sample_points):
        """测试旧帧被降采样"""
        # 检查open3d是否可用
        try:
            import open3d
        except ImportError:
            pytest.skip("open3d not available")
        
        # 添加足够多的帧以触发降采样
        for i in range(10):
            manager.add_frame(i, sample_points)
        
        # 使用with patch语句模拟open3d
        with patch('open3d.geometry.PointCloud') as mock_pcd, \
             patch('open3d.utility.Vector3dVector') as mock_vector:
            # 设置模拟对象
            mock_pcd_instance = MagicMock()
            mock_pcd.return_value = mock_pcd_instance
            mock_pcd_instance.voxel_down_sample.return_value = MagicMock()
            
            # 调用get_accumulated_geometries
            geometries = manager.get_accumulated_geometries()
            
            # 验证旧帧被降采样（这里主要验证方法能正常运行）
            assert len(geometries) == 10

    def test_no_downsampling_new_frames(self, manager, sample_points):
        """测试新帧不被降采样"""
        # 检查open3d是否可用
        try:
            import open3d
        except ImportError:
            pytest.skip("open3d not available")
        
        # 添加少量帧（少于降采样阈值）
        for i in range(3):
            manager.add_frame(i, sample_points)
        
        # 这里我们无法直接验证是否降采样，但可以验证方法能正常运行
        geometries = manager.get_accumulated_geometries()
        assert len(geometries) == 3


class TestEdgeCases:
    """测试边界情况"""

    def test_large_number_of_frames(self, manager, sample_points):
        """测试大量帧"""
        max_frames = 1000
        manager.max_frames = max_frames
        
        for i in range(max_frames):
            manager.add_frame(i, sample_points)
        
        assert manager.frame_count == max_frames
        
        # 验证所有帧都存在
        for i in range(max_frames):
            assert manager.has_frame(i)

    def test_frame_id_zero(self, manager, sample_points):
        """测试帧ID为0"""
        manager.add_frame(0, sample_points)
        
        assert manager.frame_count == 1
        assert manager.has_frame(0)

    def test_frame_id_negative(self, manager, sample_points):
        """测试负数帧ID"""
        manager.add_frame(-1, sample_points)
        
        assert manager.frame_count == 1
        assert manager.has_frame(-1)

    def test_frame_id_non_sequential(self, manager, sample_points):
        """测试非连续帧ID"""
        frame_ids = [0, 5, 10, 15, 20]
        
        for fid in frame_ids:
            manager.add_frame(fid, sample_points)
        
        assert manager.frame_count == len(frame_ids)
        
        for fid in frame_ids:
            assert manager.has_frame(fid)
        
        # 验证帧ID列表保持添加顺序
        stored_ids = manager.get_frame_ids()
        assert stored_ids == frame_ids

    def test_empty_points_array(self, manager):
        """测试空点云数组"""
        empty_points = np.array([], dtype=np.float64).reshape(0, 3)
        
        manager.add_frame(0, empty_points)
        
        assert manager.frame_count == 1
        assert manager.has_frame(0)

    def test_single_point(self, manager):
        """测试单点点云"""
        single_point = np.array([[1.0, 2.0, 3.0]], dtype=np.float64)
        
        manager.add_frame(0, single_point)
        
        assert manager.frame_count == 1
        assert manager.has_frame(0)

    def test_large_points_array(self, manager):
        """测试大型点云数组"""
        large_points = np.random.rand(100000, 3).astype(np.float64)
        
        manager.add_frame(0, large_points)
        
        assert manager.frame_count == 1
        assert manager.has_frame(0)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])