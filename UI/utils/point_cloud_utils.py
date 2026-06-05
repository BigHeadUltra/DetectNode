"""
点云处理工具模块

提供PCD文件加载、全局包围盒计算、大规模点云优化等功能。
"""

import os
import glob
import numpy as np

from utils.logger import logger


def load_pcd_file(file_path: str) -> np.ndarray:
    """
    加载PCD文件并返回点云数组

    Args:
        file_path: PCD文件路径

    Returns:
        points: (N, 3) numpy数组，dtype=float64
    
    Raises:
        FileNotFoundError: 文件不存在
    """
    # 防御性编程：检查文件是否存在
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"PCD文件不存在: {file_path}")
    
    import open3d as o3d
    pcd = o3d.io.read_point_cloud(file_path)
    points = np.asarray(pcd.points, dtype=np.float64)
    return points


def calculate_global_bbox(dir_path: str, sample_count: int = 100) -> tuple:
    """
    计算所有PCD文件的全局包围盒

    Optimization: 采样计算以提高速度

    Args:
        dir_path: PCD文件目录
        sample_count: 最大采样文件数

    Returns:
        (xmin, xmax, ymin, ymax, zmin, zmax) 带有10%边距
    """
    import open3d as o3d
    from natsort import natsorted

    if not os.path.isdir(dir_path):
        return (-10, 10, -10, 10, 0, 20)

    files = natsorted(glob.glob(os.path.join(dir_path, "*.pcd")))
    if not files:
        return (-10, 10, -10, 10, 0, 20)

    # 采样策略
    sample_step = max(1, len(files) // sample_count)

    all_points = []
    for i in range(0, len(files), sample_step):
        try:
            pcd = o3d.io.read_point_cloud(files[i])
            points = np.asarray(pcd.points)
            if len(points) > 0:
                all_points.append(points)
        except Exception as e:
            logger.warning(f"Failed to read {files[i]}: {e}")
            continue

    if not all_points:
        return (-10, 10, -10, 10, 0, 20)

    all_points = np.vstack(all_points)

    xmin, ymin, zmin = all_points.min(axis=0)
    xmax, ymax, zmax = all_points.max(axis=0)

    # 扩展 10% 边距
    margin_x = (xmax - xmin) * 0.1
    margin_y = (ymax - ymin) * 0.1
    margin_z = (zmax - zmin) * 0.1

    return (
        xmin - margin_x, xmax + margin_x,
        ymin - margin_y, ymax + margin_y,
        zmin - margin_z, zmax + margin_z
    )


def optimize_large_point_cloud(points: np.ndarray,
                                target_size: int = 50000) -> np.ndarray:
    """
    优化大规模点云（降采样）

    Args:
        points: 原始点云 (N, 3)
        target_size: 目标点数

    Returns:
        优化后的点云
    """
    if len(points) <= target_size:
        return points

    import open3d as o3d
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points)

    # 根据点数量自适应计算 voxel_size
    voxel_size = (len(points) / target_size) ** (1 / 3) * 0.01
    pcd_down = pcd.voxel_down_sample(voxel_size=voxel_size)

    return np.asarray(pcd_down.points)
