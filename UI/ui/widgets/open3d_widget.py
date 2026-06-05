"""
Open3D 可视化组件模块（matplotlib 后端）

由于 Open3D OffscreenRenderer 在 Windows 上不支持 EGL Headless，
改用 matplotlib 的 3D 渲染嵌入 PyQt5 窗口。
"""

from abc import abstractmethod
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use('Qt5Agg')
import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d import Axes3D
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QVBoxLayout, QWidget

from utils.logger import logger


class IVisualizerWidget(QWidget):
    """
    3D 可视化组件接口（抽象基类）

    职责：
    - 封装 3D 可视化生命周期
    - 提供 add/remove/update geometry 的简化 API
    """

    # 信号定义
    signal_view_changed = pyqtSignal()  # 视角变化时发射

    def __init__(self, parent=None):
        super().__init__(parent)
        self._geometry_cache: Dict[str, dict] = {}

    @abstractmethod
    def initialize_visualizer(self):
        """创建并初始化可视化组件"""
        pass

    @abstractmethod
    def cleanup(self):
        """销毁可视化组件，释放资源"""
        pass

    @abstractmethod
    def clear_all_geometries(self):
        """清除所有几何体"""
        pass

    @abstractmethod
    def add_point_cloud(self, name: str, points: np.ndarray,
                       colors: np.ndarray = None, **kwargs):
        """
        添加点云几何体

        Args:
            name: 唯一标识符（用于后续更新/删除）
            points: 点坐标 (N, 3)
            colors: 点颜色 (N, 3), 范围 [0, 1], 可选
            **kwargs: 其他参数（point_size等）
        """
        pass

    @abstractmethod
    def update_point_cloud(self, name: str, points: np.ndarray,
                          colors: np.ndarray = None):
        """更新已存在的点云（高性能，避免重建）"""
        pass

    @abstractmethod
    def remove_geometry(self, name: str):
        """按名称删除几何体"""
        pass

    @abstractmethod
    def add_line_set(self, name: str, lines: np.ndarray, colors: np.ndarray):
        """添加线段集合（用于绘制轨迹线）"""
        pass

    @abstractmethod
    def view_all(self):
        """自动调整视角以显示所有几何体"""
        pass

    @abstractmethod
    def set_background(self, color: Tuple[float, float, float]):
        """设置背景颜色"""
        pass

    @abstractmethod
    def capture_screen(self) -> np.ndarray:
        """截取当前画面（用于录制/导出）"""
        pass


class Open3DWidget(IVisualizerWidget):
    """
    3D 可视化组件 - 使用 matplotlib 后端

    将 matplotlib 的 3D 渲染嵌入 PyQt5 窗口。
    跨平台兼容，无需 EGL/Osmesa 支持。
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        # matplotlib 组件
        self._figure: Optional[Figure] = None
        self._canvas: Optional[FigureCanvas] = None
        self._ax: Optional[Axes3D] = None

        # 线段缓存
        self._line_sets: Dict[str, dict] = {}

        # 状态
        self._initialized = False

        # 配置
        self._point_size = 2.0
        self._background_color = [1.0, 1.0, 1.0]

        # 延迟绘制控制
        self._defer_draw = False

        # 固定坐标轴范围（设置后 cla() 会自动恢复）
        self._fixed_bbox = None

        # 图例相关
        self._legend_annotations = []
        self._pending_legend_entries = []

        # 初始化UI
        self._setup_ui()

    def _setup_ui(self):
        """设置UI布局"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 创建 matplotlib figure
        self._figure = Figure(dpi=100)
        self._figure.set_facecolor('white')
        self._canvas = FigureCanvas(self._figure)
        self._canvas.setMinimumSize(200, 200)

        layout.addWidget(self._canvas)

    def initialize_visualizer(self):
        """创建并初始化 matplotlib 3D 坐标系"""
        if self._initialized:
            logger.warning("Visualizer already initialized")
            return

        try:
            # 创建 3D 子图
            self._ax = self._figure.add_subplot(111, projection='3d')
            self._ax.set_facecolor('white')

            # 配置坐标轴
            self._ax.set_xlabel('X')
            self._ax.set_ylabel('Y')
            self._ax.set_zlabel('Z')

            # 设置初始视角
            self._ax.view_init(elev=30, azim=45)

            self._initialized = True
            logger.info("matplotlib 3D visualizer initialized")

        except Exception as e:
            logger.error(f"Failed to initialize visualizer: {e}", exc_info=True)
            raise

    def cleanup(self):
        """销毁可视化组件，释放资源"""
        if self._figure:
            self._figure.clear()
            self._figure = None

        self._ax = None
        self._canvas = None
        self._geometry_cache.clear()
        self._line_sets.clear()
        self._initialized = False

        logger.debug("Visualizer cleaned up")

    def clear_all_geometries(self):
        """清除所有几何体"""
        if not self._initialized or not self._ax:
            return

        try:
            # 保存当前视角
            elev = self._ax.elev
            azim = self._ax.azim

            # 清除所有 3D 集合
            self._ax.cla()

            # 恢复视角
            self._ax.view_init(elev=elev, azim=azim)

            # 重新配置坐标轴
            self._ax.set_facecolor(tuple(self._background_color))
            self._ax.set_xlabel('X')
            self._ax.set_ylabel('Y')
            self._ax.set_zlabel('Z')

            # 恢复固定坐标轴范围（cla() 会重置 xlim/ylim/zlim）
            if self._fixed_bbox is not None:
                xmin, xmax, ymin, ymax, zmin, zmax = self._fixed_bbox
                self._ax.set_xlim(xmin, xmax)
                self._ax.set_ylim(ymin, ymax)
                self._ax.set_zlim(zmin, zmax)

            self._geometry_cache.clear()
            self._line_sets.clear()

            # 清除图例标注
            self._legend_annotations.clear()
            self._pending_legend_entries.clear()

            # 刷新画布
            if not self._defer_draw:
                self._canvas.draw_idle()

            logger.debug("All geometries cleared")

        except Exception as e:
            logger.error(f"Failed to clear geometries: {e}")

    def add_point_cloud(self, name: str, points: np.ndarray,
                       colors: np.ndarray = None, **kwargs):
        """
        添加点云几何体

        Args:
            name: 唯一标识符
            points: 点坐标 (N, 3)
            colors: 点颜色 (N, 3), 范围 [0, 1], 可选
            **kwargs: 其他参数（point_size等）
        """
        if not self._initialized or not self._ax:
            logger.warning("Visualizer not initialized")
            return

        try:
            # 降采样以提高渲染性能（确定性步长，避免闪烁）
            max_points = 50000
            if len(points) > max_points:
                step = int(np.ceil(len(points) / max_points))
                indices = np.arange(0, len(points), step)[:max_points]
                points = points[indices]
                if colors is not None and len(colors) > max_points:
                    colors = colors[indices]

            # 准备坐标
            x = points[:, 0]
            y = points[:, 1]
            z = points[:, 2]

            # 准备颜色
            point_size = kwargs.get('point_size', self._point_size)
            if colors is not None and len(colors) == len(points):
                c = np.clip(colors, 0, 1)
            else:
                c = [0.2, 0.2, 0.8]  # 默认蓝色

            # 绘制散点
            scatter = self._ax.scatter(x, y, z, c=c, s=point_size * 2,
                                       depthshade=True, alpha=0.8)

            # 缓存几何体信息
            self._geometry_cache[name] = {
                'type': 'pointcloud',
                'scatter': scatter,
                'points': points,
                'colors': colors,
            }

            # 刷新画布
            if not self._defer_draw:
                self._canvas.draw_idle()
            logger.debug(f"Point cloud added: {name} ({len(points)} points)")

        except Exception as e:
            logger.error(f"Failed to add point cloud {name}: {e}")

    def update_point_cloud(self, name: str, points: np.ndarray,
                          colors: np.ndarray = None):
        """更新已存在的点云（高性能，避免重建）"""
        if not self._initialized or not self._ax:
            return

        if name not in self._geometry_cache:
            logger.warning(f"Geometry {name} not found, adding instead")
            self.add_point_cloud(name, points, colors)
            return

        try:
            # 移除旧几何体
            old_geom = self._geometry_cache[name]
            if 'scatter' in old_geom and old_geom['scatter'] is not None:
                old_geom['scatter'].remove()

            # 重新添加
            self.add_point_cloud(name, points, colors)

            logger.debug(f"Point cloud updated: {name} ({len(points)} points)")

        except Exception as e:
            logger.error(f"Failed to update point cloud {name}: {e}")

    def remove_geometry(self, name: str):
        """按名称删除几何体"""
        if not self._initialized or not self._ax:
            return

        try:
            if name in self._geometry_cache:
                geom = self._geometry_cache[name]
                if 'scatter' in geom and geom['scatter'] is not None:
                    geom['scatter'].remove()
                del self._geometry_cache[name]
                if not self._defer_draw:
                    self._canvas.draw_idle()
                logger.debug(f"Geometry removed: {name}")
            else:
                logger.warning(f"Geometry {name} not found")

        except Exception as e:
            logger.error(f"Failed to remove geometry {name}: {e}")

    def add_line_set(self, name: str, lines: np.ndarray, colors: np.ndarray):
        """
        添加线段集合（用于绘制轨迹线）

        Args:
            name: 唯一标识符
            lines: 线段端点坐标 (M, 2, 3) 或 端点索引对 + 点坐标
            colors: 线段颜色 (M, 3)
        """
        if not self._initialized or not self._ax:
            return

        try:
            # 缓存线段信息
            self._line_sets[name] = {
                'lines': lines,
                'colors': colors,
            }

            # 绘制线段
            for i, line in enumerate(lines):
                color = colors[i] if i < len(colors) else [0, 0, 0]
                if len(line) >= 2:
                    xs = [line[0][0], line[1][0]]
                    ys = [line[0][1], line[1][1]]
                    zs = [line[0][2], line[1][2]]
                    self._ax.plot(xs, ys, zs, color=color, linewidth=2)

            if not self._defer_draw:
                self._canvas.draw_idle()
            logger.debug(f"Line set added: {name}")

        except Exception as e:
            logger.error(f"Failed to add line set {name}: {e}")

    def view_all(self):
        """自动调整视角以显示所有几何体"""
        if not self._initialized or not self._ax:
            return

        try:
            # matplotlib 会自动调整坐标轴范围
            self._ax.autoscale(True)
            self._ax.set_aspect('equal')
            if not self._defer_draw:
                self._canvas.draw_idle()
            logger.debug("View adjusted to show all geometries")

        except Exception as e:
            logger.error(f"Failed to adjust view: {e}")

    def set_axes_limits(self, bbox: tuple):
        """
        设置坐标轴范围

        Args:
            bbox: (xmin, xmax, ymin, ymax, zmin, zmax)
        """
        if not self._initialized or not self._ax:
            return

        try:
            xmin, xmax, ymin, ymax, zmin, zmax = bbox
            self._ax.set_xlim(xmin, xmax)
            self._ax.set_ylim(ymin, ymax)
            self._ax.set_zlim(zmin, zmax)
            if not self._defer_draw:
                self._canvas.draw_idle()
            logger.debug(f"Axes limits set: {bbox}")

        except Exception as e:
            logger.error(f"Failed to set axes limits: {e}")

    def set_fixed_bbox(self, bbox: tuple):
        """
        设置固定坐标轴范围（清除几何体后自动恢复）

        Args:
            bbox: (xmin, xmax, ymin, ymax, zmin, zmax)
        """
        self._fixed_bbox = bbox
        self.set_axes_limits(bbox)

    def set_background(self, color: Tuple[float, float, float]):
        """设置背景颜色"""
        self._background_color = list(color)

        if self._initialized and self._figure and self._ax:
            try:
                self._figure.set_facecolor(color)
                self._ax.set_facecolor(color)
                if not self._defer_draw:
                    self._canvas.draw_idle()
            except Exception as e:
                logger.error(f"Failed to set background: {e}")

    def capture_screen(self) -> np.ndarray:
        """截取当前画面（用于录制/导出）"""
        if not self._initialized or not self._canvas:
            return np.zeros((100, 100, 3), dtype=np.uint8)

        try:
            # 渲染画布
            self._canvas.draw()

            # 获取 RGBA 数据
            buf = np.frombuffer(self._canvas.buffer_rgba(), dtype=np.uint8)
            w, h = self._canvas.get_width_height()
            buf = buf.reshape((h, w, 4))

            # 转换为 RGB
            return buf[:, :, :3].copy()

        except Exception as e:
            logger.error(f"Failed to capture screen: {e}")
            return np.zeros((100, 100, 3), dtype=np.uint8)

    # ========== 批量绘制控制 ==========

    def begin_batch(self):
        """开始批量更新模式，延迟所有绘制操作"""
        self._defer_draw = True

    def end_batch(self):
        """结束批量更新模式，执行一次绘制"""
        self._defer_draw = False
        if self._canvas:
            self._canvas.draw_idle()

    # ========== 批量线段绘制 ==========

    def add_line_set_batched(self, name: str, points: np.ndarray, color: tuple):
        """
        批量绘制折线轨迹（单次 plot 调用）

        用单次 ax.plot() 调用绘制整条折线，替换旧的 N 次独立 plot。

        Args:
            name: 唯一标识符
            points: 轨迹点序列 (K, 3)，按顺序连接
            color: 统一线条颜色 (r, g, b)
        """
        if not self._initialized or not self._ax:
            return
        if len(points) < 2:
            return

        try:
            # 替换已存在的同名轨迹
            if name in self._line_sets:
                old = self._line_sets[name]
                if 'plot_handle' in old and old['plot_handle'] is not None:
                    try:
                        old['plot_handle'].remove()
                    except Exception:
                        pass

            # 单次 plot 调用绘制整条轨迹
            handle = self._ax.plot(
                points[:, 0], points[:, 1], points[:, 2],
                color=color, linewidth=2
            )[0]

            self._line_sets[name] = {
                'points': points,
                'color': color,
                'plot_handle': handle,
            }

            if not self._defer_draw:
                self._canvas.draw_idle()

            logger.debug(f"Batched line set added: {name} ({len(points)} points)")

        except Exception as e:
            logger.error(f"Failed to add batched line set {name}: {e}")

    def add_scatter_point(self, name: str, point: np.ndarray, color: tuple, size: int = 16):
        """
        绘制单个散点（用于轨迹的第一个点）

        Args:
            name: 唯一标识符
            point: 点坐标 (3,)
            color: 点颜色 (r, g, b)
            size: 点大小
        """
        if not self._initialized or not self._ax:
            return

        try:
            # 替换已存在的同名散点
            if name in self._line_sets:
                old = self._line_sets[name]
                if 'scatter_handle' in old and old['scatter_handle'] is not None:
                    try:
                        old['scatter_handle'].remove()
                    except Exception:
                        pass

            # 绘制散点
            handle = self._ax.scatter(
                [point[0]], [point[1]], [point[2]],
                color=color, s=size, marker='o'
            )

            self._line_sets[name] = {
                'point': point,
                'color': color,
                'scatter_handle': handle,
            }

            if not self._defer_draw:
                self._canvas.draw_idle()

            logger.debug(f"Scatter point added: {name}")

        except Exception as e:
            logger.error(f"Failed to add scatter point {name}: {e}")

    # ========== 增量轨迹绘制 ==========

    def update_trajectory(self, uid: int, points: np.ndarray, color: tuple):
        """
        增量更新轨迹（替换方式）

        Args:
            uid: 轨迹ID
            points: 轨迹点数组 (N, 3)
            color: 轨迹颜色
        """
        if not self._initialized or not self._ax:
            return

        name = f"trajectory_{uid}"

        try:
            # 删除旧轨迹
            if name in self._line_sets:
                old = self._line_sets[name]
                if 'plot_handle' in old and old['plot_handle'] is not None:
                    try:
                        old['plot_handle'].remove()
                    except Exception:
                        pass

            if len(points) >= 2:
                # 绘制线段
                handle = self._ax.plot(
                    points[:, 0], points[:, 1], points[:, 2],
                    color=color, linewidth=2
                )[0]

                self._line_sets[name] = {
                    'points': points,
                    'color': color,
                    'plot_handle': handle,
                }

                logger.debug(f"Trajectory updated: {name} ({len(points)} points)")
            elif len(points) == 1:
                # 绘制散点
                handle = self._ax.scatter(
                    [points[0][0]], [points[0][1]], [points[0][2]],
                    color=color, s=16, marker='o'
                )

                self._line_sets[name] = {
                    'points': points,
                    'color': color,
                    'scatter_handle': handle,
                }

                logger.debug(f"Trajectory scatter added: {name}")

            if not self._defer_draw:
                self._canvas.draw_idle()

        except Exception as e:
            logger.error(f"Failed to update trajectory {name}: {e}")

    # ========== UID 图例 ==========

    def clear_legend(self):
        """清除图例区域"""
        for ann in self._legend_annotations:
            try:
                ann.remove()
            except Exception:
                pass
        self._legend_annotations.clear()
        self._pending_legend_entries.clear()

    def add_legend_entry(self, label: str, color: tuple):
        """添加一个图例条目（延迟到 finalize_legend 时绘制）"""
        self._pending_legend_entries.append((label, color))

    def finalize_legend(self):
        """渲染所有待绘制的图例条目（右上角文本标注）"""
        if not self._initialized or not self._ax:
            return

        entries = self._pending_legend_entries
        self._pending_legend_entries = []

        for i, (label, color) in enumerate(entries):
            ann = self._ax.text2D(
                0.98, 0.98 - i * 0.04,
                f"  {label}",
                transform=self._ax.transAxes,
                fontsize=9,
                color=color,
                verticalalignment='top',
                family='monospace',
                bbox=dict(boxstyle='round,pad=0.2', facecolor='white',
                          edgecolor=color, alpha=0.8)
            )
            self._legend_annotations.append(ann)

    def resizeEvent(self, event):
        """窗口大小变化事件"""
        super().resizeEvent(event)
        if self._canvas and not self._defer_draw:
            self._canvas.draw_idle()

    def closeEvent(self, event):
        """窗口关闭事件"""
        self.cleanup()
        super().closeEvent(event)
