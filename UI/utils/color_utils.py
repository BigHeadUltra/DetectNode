"""
颜色工具模块

参考 ui.md 第7.3节，提供高度灰度映射和UID颜色分配功能。
"""

import colorsys
import numpy as np


def height_to_grayscale(points: np.ndarray, z_range: tuple) -> np.ndarray:
    """
    将 Z 坐标映射为灰度颜色

    Args:
        points: (N, 3) 点云
        z_range: (z_min, z_max)

    Returns:
        colors: (N, 3) 灰度颜色数组，范围 [0, 1]
    """
    z = points[:, 2]
    z_span = z_range[1] - z_range[0]
    if z_span < 1e-6:
        z_span = 1.0
    normalized = (z - z_range[0]) / z_span
    normalized = np.clip(normalized, 0, 1)

    # 生成灰度颜色 (N, 3)
    colors = np.tile(normalized.reshape(-1, 1), (1, 3))
    return colors.astype(np.float64)


# 高频使用的预定义颜色（易区分）
_PREDEFINED_COLORS = [
    (1.0, 0.0, 0.0),    # 红
    (0.0, 0.5, 0.0),    # 绿
    (0.0, 0.0, 1.0),    # 蓝
    (1.0, 1.0, 0.0),    # 黄
    (1.0, 0.0, 1.0),    # 品红
    (0.0, 1.0, 1.0),    # 青
    (1.0, 0.5, 0.0),    # 橙
    (0.5, 0.0, 0.5),    # 紫
    (0.0, 0.5, 0.5),    # 深青
    (0.5, 0.5, 0.0),    # 橄榄
]


def get_uid_color(uid: int, total_uids: int = 100) -> tuple:
    """
    为 UID 分配唯一颜色（HSV 色环均匀采样）

    保证：
    1. 相邻 UID 颜色差异明显
    2. 总 UID 数量变化时颜色保持稳定
    3. 前 10 种颜色为高区分度预定义色
    """
    if uid < len(_PREDEFINED_COLORS):
        return _PREDEFINED_COLORS[uid]

    # 使用黄金角度分布（更均匀）
    golden_angle = 137.508 * np.pi / 180
    hue = ((uid - len(_PREDEFINED_COLORS)) * golden_angle) % 1.0

    # HSV to RGB (saturation=0.85, value=0.95)
    r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 0.95)
    return (r, g, b)


def make_color_array(n: int, color: tuple) -> np.ndarray:
    """
    生成统一颜色的数组

    Args:
        n: 点数量
        color: (r, g, b) 颜色元组，范围 [0, 1]

    Returns:
        colors: (n, 3) 颜色数组
    """
    return np.tile(np.array(color, dtype=np.float64), (n, 1))
