"""
TrajectoryManager 测试用例

测试轨迹管理器的核心功能：
1. 添加和更新轨迹
2. 获取轨迹数据
3. 移除轨迹
4. 清空所有轨迹
5. 轨迹点操作
"""

import os
import sys
import pytest
import numpy as np

# 添加项目根目录到路径
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 添加UI目录到路径
ui_dir = os.path.join(project_root, 'UI')
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

# 导入被测试的模块
from core.models import TrajectoryManager, Trajectory


@pytest.fixture
def manager():
    """创建TrajectoryManager实例"""
    return TrajectoryManager()


@pytest.fixture
def sample_points():
    """创建示例轨迹点"""
    return [
        (1.0, 2.0, 3.0),
        (4.0, 5.0, 6.0),
        (7.0, 8.0, 9.0)
    ]


class TestTrajectoryManagerInitialization:
    """测试初始化状态"""

    def test_initial_state(self, manager):
        """测试初始状态正确"""
        assert manager.trajectory_count == 0
        assert manager.get_all_trajectories() == {}

    def test_initial_empty_trajectories(self, manager):
        """测试初始轨迹字典为空"""
        assert len(manager.get_all_trajectories()) == 0


class TestTrajectoryAddition:
    """测试轨迹添加功能"""

    def test_add_single_trajectory(self, manager, sample_points):
        """测试添加单条轨迹"""
        uid = 1
        point = sample_points[0]
        
        trajectory = manager.add_or_update_trajectory(uid, point)
        
        assert trajectory is not None
        assert trajectory.uid == uid
        assert trajectory.point_count == 1
        assert trajectory.points[0] == point

    def test_update_existing_trajectory(self, manager, sample_points):
        """测试更新现有轨迹"""
        uid = 1
        
        # 添加第一个点
        manager.add_or_update_trajectory(uid, sample_points[0])
        
        # 添加第二个点
        trajectory = manager.add_or_update_trajectory(uid, sample_points[1])
        
        assert trajectory.point_count == 2
        assert trajectory.points[0] == sample_points[0]
        assert trajectory.points[1] == sample_points[1]

    def test_add_multiple_trajectories(self, manager, sample_points):
        """测试添加多条轨迹"""
        for i, point in enumerate(sample_points):
            manager.add_or_update_trajectory(i, point)
        
        assert manager.trajectory_count == len(sample_points)
        
        # 验证每条轨迹
        for i, point in enumerate(sample_points):
            trajectory = manager.get_trajectory(i)
            assert trajectory is not None
            assert trajectory.points[0] == point

    def test_trajectory_count(self, manager, sample_points):
        """测试轨迹计数"""
        assert manager.trajectory_count == 0
        
        manager.add_or_update_trajectory(1, sample_points[0])
        assert manager.trajectory_count == 1
        
        manager.add_or_update_trajectory(2, sample_points[1])
        assert manager.trajectory_count == 2
        
        # 更新现有轨迹不应增加计数
        manager.add_or_update_trajectory(1, sample_points[2])
        assert manager.trajectory_count == 2


class TestTrajectoryRetrieval:
    """测试轨迹获取功能"""

    def test_get_existing_trajectory(self, manager, sample_points):
        """测试获取现有轨迹"""
        uid = 1
        manager.add_or_update_trajectory(uid, sample_points[0])
        
        trajectory = manager.get_trajectory(uid)
        
        assert trajectory is not None
        assert trajectory.uid == uid

    def test_get_nonexistent_trajectory(self, manager):
        """测试获取不存在的轨迹"""
        trajectory = manager.get_trajectory(999)
        assert trajectory is None

    def test_has_trajectory(self, manager, sample_points):
        """测试检查轨迹是否存在"""
        uid = 1
        
        assert not manager.has_trajectory(uid)
        
        manager.add_or_update_trajectory(uid, sample_points[0])
        
        assert manager.has_trajectory(uid)

    def test_get_all_trajectories(self, manager, sample_points):
        """测试获取所有轨迹"""
        # 添加多条轨迹
        for i, point in enumerate(sample_points):
            manager.add_or_update_trajectory(i, point)
        
        all_trajectories = manager.get_all_trajectories()
        
        assert len(all_trajectories) == len(sample_points)
        for i in range(len(sample_points)):
            assert i in all_trajectories

    def test_get_trajectory_points(self, manager, sample_points):
        """测试获取轨迹点数组"""
        uid = 1
        for point in sample_points:
            manager.add_or_update_trajectory(uid, point)
        
        points_array = manager.get_trajectory_points(uid)
        
        assert isinstance(points_array, np.ndarray)
        assert len(points_array) == len(sample_points)
        
        # 验证点坐标
        for i, point in enumerate(sample_points):
            np.testing.assert_array_almost_equal(points_array[i], point)

    def test_get_trajectory_points_empty(self, manager):
        """测试获取不存在轨迹的点数组"""
        points_array = manager.get_trajectory_points(999)
        
        assert isinstance(points_array, np.ndarray)
        assert len(points_array) == 0


class TestTrajectoryRemoval:
    """测试轨迹移除功能"""

    def test_remove_existing_trajectory(self, manager, sample_points):
        """测试移除现有轨迹"""
        uid = 1
        manager.add_or_update_trajectory(uid, sample_points[0])
        
        manager.remove_trajectory(uid)
        
        assert manager.trajectory_count == 0
        assert manager.get_trajectory(uid) is None
        assert not manager.has_trajectory(uid)

    def test_remove_nonexistent_trajectory(self, manager):
        """测试移除不存在的轨迹（不应报错）"""
        # 尝试移除不存在的轨迹
        manager.remove_trajectory(999)
        
        # 确保管理器状态不变
        assert manager.trajectory_count == 0

    def test_remove_trajectory_from_multiple(self, manager, sample_points):
        """测试从多条轨迹中移除一条"""
        # 添加多条轨迹
        for i, point in enumerate(sample_points):
            manager.add_or_update_trajectory(i, point)
        
        # 移除第二条轨迹
        manager.remove_trajectory(1)
        
        assert manager.trajectory_count == 2
        assert manager.has_trajectory(0)
        assert not manager.has_trajectory(1)
        assert manager.has_trajectory(2)

    def test_clear_all_trajectories(self, manager, sample_points):
        """测试清空所有轨迹"""
        # 添加多条轨迹
        for i, point in enumerate(sample_points):
            manager.add_or_update_trajectory(i, point)
        
        manager.clear()
        
        assert manager.trajectory_count == 0
        assert manager.get_all_trajectories() == {}


class TestTrajectoryPointOperations:
    """测试轨迹点操作"""

    def test_trajectory_add_point(self, manager, sample_points):
        """测试Trajectory对象的add_point方法"""
        uid = 1
        trajectory = manager.add_or_update_trajectory(uid, sample_points[0])
        
        trajectory.add_point(sample_points[1])
        
        assert trajectory.point_count == 2
        assert trajectory.points[0] == sample_points[0]
        assert trajectory.points[1] == sample_points[1]

    def test_trajectory_get_last_point(self, manager, sample_points):
        """测试获取最后一个点"""
        uid = 1
        trajectory = manager.add_or_update_trajectory(uid, sample_points[0])
        
        # 只有一个点时
        assert trajectory.get_last_point() == sample_points[0]
        
        # 添加更多点
        trajectory.add_point(sample_points[1])
        trajectory.add_point(sample_points[2])
        
        assert trajectory.get_last_point() == sample_points[2]

    def test_trajectory_get_previous_point(self, manager, sample_points):
        """测试获取倒数第二个点"""
        uid = 1
        trajectory = manager.add_or_update_trajectory(uid, sample_points[0])
        
        # 只有一个点时，应返回None
        assert trajectory.get_previous_point() is None
        
        # 添加第二个点
        trajectory.add_point(sample_points[1])
        assert trajectory.get_previous_point() == sample_points[0]
        
        # 添加第三个点
        trajectory.add_point(sample_points[2])
        assert trajectory.get_previous_point() == sample_points[1]

    def test_trajectory_point_count_property(self, manager, sample_points):
        """测试轨迹点数量属性"""
        uid = 1
        trajectory = manager.add_or_update_trajectory(uid, sample_points[0])
        
        assert trajectory.point_count == 1
        
        trajectory.add_point(sample_points[1])
        assert trajectory.point_count == 2
        
        trajectory.add_point(sample_points[2])
        assert trajectory.point_count == 3


class TestEdgeCases:
    """测试边界情况"""

    def test_large_number_of_trajectories(self, manager):
        """测试大量轨迹"""
        num_trajectories = 1000
        
        for i in range(num_trajectories):
            point = (float(i), float(i * 2), float(i * 3))
            manager.add_or_update_trajectory(i, point)
        
        assert manager.trajectory_count == num_trajectories
        
        # 验证所有轨迹都存在
        for i in range(num_trajectories):
            assert manager.has_trajectory(i)
            trajectory = manager.get_trajectory(i)
            assert trajectory.points[0] == (float(i), float(i * 2), float(i * 3))

    def test_large_number_of_points_per_trajectory(self, manager):
        """测试单条轨迹的大量点"""
        uid = 1
        num_points = 10000
        
        for i in range(num_points):
            point = (float(i), float(i * 0.1), float(i * 0.01))
            manager.add_or_update_trajectory(uid, point)
        
        trajectory = manager.get_trajectory(uid)
        assert trajectory.point_count == num_points
        
        # 验证最后一个点
        expected_last = (float(num_points - 1), float((num_points - 1) * 0.1), float((num_points - 1) * 0.01))
        assert trajectory.get_last_point() == expected_last

    def test_duplicate_points(self, manager):
        """测试重复点"""
        uid = 1
        point = (1.0, 2.0, 3.0)
        
        # 添加相同的点多次
        for _ in range(5):
            manager.add_or_update_trajectory(uid, point)
        
        trajectory = manager.get_trajectory(uid)
        assert trajectory.point_count == 5
        
        # 验证所有点都是相同的
        for p in trajectory.points:
            assert p == point

    def test_zero_coordinates(self, manager):
        """测试零坐标点"""
        uid = 1
        point = (0.0, 0.0, 0.0)
        
        manager.add_or_update_trajectory(uid, point)
        trajectory = manager.get_trajectory(uid)
        
        assert trajectory.points[0] == point

    def test_negative_coordinates(self, manager):
        """测试负坐标点"""
        uid = 1
        point = (-1.0, -2.0, -3.0)
        
        manager.add_or_update_trajectory(uid, point)
        trajectory = manager.get_trajectory(uid)
        
        assert trajectory.points[0] == point

    def test_float_precision(self, manager):
        """测试浮点数精度"""
        uid = 1
        point = (1.123456789, 2.987654321, 3.141592653)
        
        manager.add_or_update_trajectory(uid, point)
        trajectory = manager.get_trajectory(uid)
        
        # 使用numpy进行精度比较
        np.testing.assert_array_almost_equal(trajectory.points[0], point, decimal=10)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])