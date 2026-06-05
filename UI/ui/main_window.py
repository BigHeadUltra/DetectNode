"""
主窗口模块

参考 ui.md 第4.3节，应用程序的顶层容器。
"""

import os
import time
from typing import Optional

from PyQt5.QtCore import Qt, QThread
from PyQt5.QtWidgets import (
    QLabel,
    QMainWindow,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from core.controller import PlaybackController, PlaybackState
from core.interfaces import DummyTrackingCore, TrackingCoreInterface
from core.models import Task, TaskResult
from ui.widgets.control_panel import ControlPanel
from ui.widgets.open3d_widget import Open3DWidget
from utils.color_utils import get_uid_color, make_color_array
from utils.config_manager import ConfigManager
from utils.logger import logger
from workers.worker_thread import WorkerThread

# 三图固定坐标轴范围，避免参考系随数据变化
FIXED_AXIS_RANGE = (0, 1100, 0, 1100, 0, 1100)


class MainWindow(QMainWindow):
    """
    主窗口 - 应用程序的顶层容器

    职责：
    1. 组装所有子组件
    2. 连接信号槽
    3. 协调全局状态
    4. 处理窗口级别的事件（关闭、缩放等）
    """

    def __init__(self, tracking_core: TrackingCoreInterface = None,
                 config_path: str = "config.json"):
        super().__init__()

        # 注入算法实例（如果没有则使用空实现）
        self._tracking_core = tracking_core or DummyTrackingCore()

        # 配置管理
        self._config_manager = ConfigManager(config_path)
        self._config = self._config_manager.config

        # 核心组件
        self._controller = PlaybackController()

        # UI组件
        self._splitter: Optional[QSplitter] = None
        self._left_widget: Optional[Open3DWidget] = None
        self._middle_widget: Optional[Open3DWidget] = None
        self._right_widget: Optional[Open3DWidget] = None
        self._control_panel: Optional[ControlPanel] = None
        self._status_bar: Optional[QStatusBar] = None

        # 工作线程
        self._worker: Optional[WorkerThread] = None

        # 状态
        self._current_mode = 'preview'  # 'preview' or 'play'
        self._auto_play_expected_frame = -1  # 自动播放预期帧，防止重复入队
        self._track_history = {}  # uid → list of (x, y, z)，用于轨迹显示
        self._generation = 0  # 目录切换代次，每次切换目录递增

        # 初始化 UI
        self._setup_ui()
        self._initialize_worker()
        self._connect_signals()
        self._apply_style()

        # 初始化算法
        self._tracking_core.initialize()

        logger.info("MainWindow initialized")

    def _setup_ui(self):
        """构建 UI 布局"""
        # 设置窗口属性
        self.setWindowTitle("点云播放与轨迹跟踪演示系统")
        self.setMinimumSize(1200, 800)
        self.resize(1600, 1000)

        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(5, 5, 5, 5)

        # 水平分割器（四列布局：左图 | 中图 | 右图 | 控制面板）
        self._splitter = QSplitter(Qt.Horizontal)

        # ===== 左侧面板 =====
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 5, 5, 5)

        self._label_left_title = QLabel("原始点云")
        self._label_left_title.setAlignment(Qt.AlignCenter)
        self._label_left_title.setObjectName("leftTitle")
        left_layout.addWidget(self._label_left_title)

        self._left_widget = Open3DWidget()
        self._left_widget.setObjectName("leftViewer")
        left_layout.addWidget(self._left_widget, stretch=1)

        # ===== 中间面板 =====
        middle_panel = QWidget()
        middle_layout = QVBoxLayout(middle_panel)
        middle_layout.setContentsMargins(5, 5, 5, 5)

        self._label_middle_title = QLabel("聚类质心")
        self._label_middle_title.setAlignment(Qt.AlignCenter)
        self._label_middle_title.setObjectName("middleTitle")
        middle_layout.addWidget(self._label_middle_title)

        self._middle_widget = Open3DWidget()
        self._middle_widget.setObjectName("middleViewer")
        middle_layout.addWidget(self._middle_widget, stretch=1)

        # ===== 右侧面板 =====
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(5, 5, 5, 5)

        self._label_right_title = QLabel("输出轨迹")
        self._label_right_title.setAlignment(Qt.AlignCenter)
        self._label_right_title.setObjectName("rightTitle")
        right_layout.addWidget(self._label_right_title)

        self._right_widget = Open3DWidget()
        self._right_widget.setObjectName("rightViewer")
        right_layout.addWidget(self._right_widget, stretch=1)

        # 控制面板
        self._control_panel = ControlPanel()
        self._control_panel.setMinimumWidth(250)

        # 组装 splitter: 左 | 中 | 右 | 控制
        self._splitter.addWidget(left_panel)
        self._splitter.addWidget(middle_panel)
        self._splitter.addWidget(right_panel)
        self._splitter.addWidget(self._control_panel)
        self._splitter.setSizes([350, 350, 350, 250])

        main_layout.addWidget(self._splitter)

        # 状态栏
        self._status_bar = self.statusBar()
        self._status_bar.showMessage("就绪")

        # 初始化3D视图
        self._left_widget.initialize_visualizer()
        self._middle_widget.initialize_visualizer()
        self._right_widget.initialize_visualizer()

        # 设置默认背景
        bg_color = self._config.get('view', {}).get('background_color', [1.0, 1.0, 1.0])
        self._left_widget.set_background(tuple(bg_color))
        self._middle_widget.set_background(tuple(bg_color))
        self._right_widget.set_background(tuple(bg_color))

        # 启动时最大化窗口
        self.showMaximized()

    def _initialize_worker(self):
        """初始化工作线程"""
        self._worker = WorkerThread(self._tracking_core)
        self._worker.start()
        logger.info("Worker thread initialized and started")

    def _connect_signals(self):
        """连接所有信号槽"""
        # 控制面板信号
        self._control_panel.signal_dir_selected.connect(self._on_dir_selected)
        self._control_panel.signal_frame_changed.connect(self._on_frame_changed)
        self._control_panel.signal_play_clicked.connect(self._on_play_clicked)
        self._control_panel.signal_pause_clicked.connect(self._on_pause_clicked)
        self._control_panel.signal_mode_changed.connect(self._on_mode_changed)

        # 工作线程信号
        self._worker.signals.result_ready.connect(self._on_result_ready)
        self._worker.signals.error_occurred.connect(self._show_error)
        self._worker.signals.status_changed.connect(self._update_status)

        # 播放控制器回调
        self._controller.on_state_changed = self._on_playback_state_changed

        logger.debug("Signals connected")

    def _apply_style(self):
        """应用样式表"""
        style_path = os.path.join(os.path.dirname(__file__), 'styles', 'style.qss')
        if os.path.exists(style_path):
            with open(style_path, 'r', encoding='utf-8') as f:
                self.setStyleSheet(f.read())
            logger.info(f"Style applied from: {style_path}")
        else:
            logger.warning(f"Style file not found: {style_path}")

    # ========== 核心槽函数 ==========

    def _on_result_ready(self, result: TaskResult):
        """处理工作线程返回的结果 — 三图显示逻辑"""
        # 丢弃过期目录的结果
        if result.generation != self._generation:
            logger.debug(f"Stale result ignored: frame {result.frame_id}, "
                         f"gen={result.generation} != current={self._generation}")
            return

        if not result.success:
            self._show_error(f"帧 {result.frame_id}: {result.error_message}")
            self._stop_playback()
            return

        if result.cancelled:
            self._update_status("任务已取消")
            return

        current_mode = self._controller.mode

        # ===== 左图：原始点云（批量绘制）=====
        self._left_widget.begin_batch()
        try:
            self._left_widget.clear_all_geometries()
            color = tuple(self._config.get('point_cloud', {}).get('left_cloud_color', [0.1, 0.1, 0.1]))
            colors = make_color_array(len(result.frame_data.points), color)
            self._left_widget.add_point_cloud(
                name="current_frame",
                points=result.frame_data.points, colors=colors
            )
        finally:
            self._left_widget.end_batch()

        # ===== 中图：聚类质心（批量绘制）=====
        self._middle_widget.begin_batch()
        try:
            self._middle_widget.clear_all_geometries()
            if result.tracking_result and result.tracking_result.metadata:
                centroids = result.tracking_result.metadata.get('centroids')
                if centroids is not None and len(centroids) > 0:
                    centroid_color = (1.0, 0.0, 0.0)
                    centroid_colors = make_color_array(len(centroids), centroid_color)
                    self._middle_widget.add_point_cloud(
                        name="centroids",
                        points=centroids, colors=centroid_colors,
                        point_size=8.0
                    )
        finally:
            self._middle_widget.end_batch()

        # ===== 右图：输出轨迹（仅跟踪模式）=====
        if current_mode == 'play' and result.tracking_result:
            is_seeking = (self._controller.state == PlaybackState.SEEKING
                          or self._controller.is_seeking_backward)
            self._update_right_view(result.tracking_result, result.frame_id,
                                   not is_seeking)
            if is_seeking:
                self._controller.is_seeking_backward = False
        else:
            self._right_widget.begin_batch()
            try:
                self._right_widget.clear_all_geometries()
            finally:
                self._right_widget.end_batch()

        # ===== 更新状态 =====
        self._control_panel.update_frame_display(result.frame_id)
        self._status_bar.showMessage(
            f"帧 {result.frame_id} | "
            f"耗时: {result.total_elapsed_ms:.1f}ms | "
            f"模式: {'预览' if current_mode == 'preview' else '跟踪'}"
        )

        # ===== 自动播放下一帧 =====
        if self._controller.is_playing:
            # 只从预期帧驱动自动播放，防止重复入队
            if result.frame_id == self._auto_play_expected_frame:
                next_frame = result.frame_id + 1
                if next_frame < self._controller.total_frames:
                    self._auto_play_expected_frame = next_frame
                    self._enqueue_frame_task(next_frame)
                else:
                    # 播放结束
                    self._auto_play_expected_frame = -1
                    self._stop_playback()
                    self._status_bar.showMessage("播放完成")

    def _update_right_view(self, tracking_result, frame_id: int,
                          should_accumulate: bool):
        """更新右侧轨迹视图（仅轨迹线 + UID 图例）"""
        import numpy as np
        from utils.logger import logger
        from utils.error_codes import log_debug, ErrorCodeManager

        self._right_widget.begin_batch()
        try:
            if not should_accumulate:
                self._right_widget.clear_all_geometries()
                self._track_history.clear()

            # 标记是否有新轨迹ID（用于优化图例更新）
            new_uids = set()

            # 记录本帧收到的对象数量
            obj_count = len(tracking_result.objects)
            obj_uids = [obj.uid for obj in tracking_result.objects]
            
            for obj in tracking_result.objects:
                # 按UID分配颜色（保持航迹颜色一致性）
                color = get_uid_color(obj.uid)

                # 更新轨迹历史
                if obj.uid not in self._track_history:
                    self._track_history[obj.uid] = []
                    new_uids.add(obj.uid)  # 新轨迹ID
                self._track_history[obj.uid].append(obj.center)

                # 使用增量绘制方法更新轨迹
                trajectory_points = np.array(self._track_history[obj.uid])
                self._right_widget.update_trajectory(
                    uid=obj.uid,
                    points=trajectory_points,
                    color=color
                )

            # 优化：只在有新轨迹ID或清空后重新绘制图例（减少闪烁）
            if new_uids or not should_accumulate:
                self._right_widget.clear_legend()
                # 绘制所有已存在的轨迹图例（不仅仅是当前帧的）
                for uid in self._track_history.keys():
                    self._right_widget.add_legend_entry(
                        label=f"ID {uid}",
                        color=get_uid_color(uid)
                    )
                self._right_widget.finalize_legend()

            # 记录详细日志
            log_debug(
                ErrorCodeManager.TRACK_OBJECT_CREATED,
                f"frame={frame_id}, objects={obj_count}, uids={obj_uids}, total_tracks={len(self._track_history)}",
                "MainWindow"
            )
            logger.debug(f"Right view updated: frame={frame_id}, trajectories={len(self._track_history)}")
        finally:
            self._right_widget.end_batch()

    def _on_dir_selected(self, dir_path: str):
        """选择新目录"""
        # 0. 递增代次（旧结果到达时会被 _on_result_ready 过滤）
        self._generation += 1

        # 1. 停止一切
        self._stop_playback()
        self._worker.cancel_all()

        # 2. 等待工作线程空闲（最多 1 秒）
        deadline = time.time() + 1.0
        while self._worker.is_processing and time.time() < deadline:
            QThread.msleep(50)
            from PyQt5.QtWidgets import QApplication
            QApplication.processEvents()

        # 3. 加载新目录
        if not self._controller.load_directory(dir_path):
            self._show_error(f"加载目录失败: {dir_path}")
            return

        # 4. 清空所有显示
        self._left_widget.clear_all_geometries()
        self._middle_widget.clear_all_geometries()
        self._right_widget.clear_all_geometries()
        self._track_history.clear()  # 清除轨迹历史

        # 4.5 清空帧缓存
        self._worker.clear_cache()

        # 5. 重置算法
        self._tracking_core.reset()

        # 6. 设置固定坐标轴范围
        self._left_widget.set_fixed_bbox(FIXED_AXIS_RANGE)
        self._middle_widget.set_fixed_bbox(FIXED_AXIS_RANGE)
        self._right_widget.set_fixed_bbox(FIXED_AXIS_RANGE)

        # 7. 更新控件
        self._control_panel.set_frame_range(0, self._controller.total_frames - 1)
        self._control_panel.set_frame_position(0)
        self._control_panel.set_play_state(False)

        # 8. 更新状态栏
        self._status_bar.showMessage(
            f"已加载 {self._controller.total_frames} 帧: {dir_path}"
        )

        # 9. 自动加载第一帧（清除取消标志后入队）
        if self._controller.total_frames > 0:
            self._worker.clear_cancel_flag()
            self._enqueue_frame_task(0)

        logger.info(f"Directory loaded: {dir_path} ({self._controller.total_frames} frames)")

    def _on_frame_changed(self, frame_id: int):
        """进度条值改变时的处理（用户拖拽或点击）"""
        # 1. 验证 frame_id 有效范围
        frame_id = max(0, min(frame_id, self._controller.total_frames - 1))

        # 2. 如果正在播放，先停止
        was_playing = self._controller.is_playing
        if was_playing:
            self._stop_playback()

        # 3. 取消所有待处理任务
        self._worker.cancel_all()
        self._worker.clear_cancel_flag()

        # 4. 检测是否向后跳转
        if frame_id < self._controller.current_frame:
            self._handle_backward_seek(frame_id)
        else:
            self._controller.is_seeking_backward = False

        # 5. 更新控制器状态
        self._controller.seek_to(frame_id)

        # 6. 立即发送新帧任务（高优先级）
        self._enqueue_frame_task(frame_id, priority=10)

    def _handle_backward_seek(self, target_frame: int):
        """处理向后跳转 - 清空右图相关数据，等待重新上报"""
        self._controller.is_seeking_backward = True
        
        # 只有当缓存有轨迹数据时才清空，避免频繁刷新
        if self._track_history:
            self._right_widget.clear_all_geometries()
            self._right_widget.clear_legend()
            self._track_history.clear()
            self._worker.clear_cache()  # 清空worker帧缓存，强制重新计算
            logger.debug(f"Backward seek: right view cleared, will replay from frame {target_frame}")
        else:
            logger.debug(f"Backward seek: no track data, skip clear")

    def _on_play_clicked(self):
        """播放按钮点击"""
        if self._controller.total_frames == 0:
            self._show_error("请先选择包含 PCD 文件的目录")
            return

        # 如果在最后一帧，重置到第一帧
        if self._controller.current_frame >= self._controller.total_frames - 1:
            self._controller.current_frame = 0
            self._control_panel.set_frame_position(0)

        # 清除取消标志和待处理队列，防止重复任务
        self._worker.clear_cancel_flag()
        self._worker.clear_queue()

        # 设置自动播放预期帧
        self._auto_play_expected_frame = self._controller.current_frame

        # 开始播放
        self._controller.start_playback()
        self._control_panel.set_play_state(True)

        # 发送当前帧任务
        self._enqueue_frame_task(self._controller.current_frame)

        logger.info("Playback started")

    def _on_pause_clicked(self):
        """暂停按钮点击"""
        self._controller.pause_playback()
        self._control_panel.set_play_state(False)
        logger.info("Playback paused")

    def _stop_playback(self):
        """停止播放"""
        self._auto_play_expected_frame = -1
        self._controller.stop_playback()
        self._control_panel.set_play_state(False)
        self._worker.cancel_all()

    def _on_mode_changed(self, new_mode: str):
        """预览/播放模式切换"""
        from utils.error_codes import log_info, log_error, ErrorCodeManager

        # 0. 记录模式切换
        log_info(ErrorCodeManager.UI_MODE_CHANGE, f"{self._current_mode} -> {new_mode}", "MainWindow")

        # 1. 如果正在播放，先停止播放（状态同步）
        if self._controller.is_playing:
            self._stop_playback()
            log_info(ErrorCodeManager.UI_PLAY_STOP, "Mode change triggered", "MainWindow")

        # 2. 如果正在处理任务，先取消
        if self._worker.is_processing:
            self._worker.cancel_all()
            QThread.msleep(200)

        # 3. 清除取消标志
        self._worker.clear_cancel_flag()

        # 4. 更新模式
        self._current_mode = new_mode
        self._controller.mode = new_mode

        # 5. 保持播放按钮状态与控制器一致
        self._control_panel.set_play_state(self._controller.is_playing)

        # 6. 清空三图视图（使用批量绘制减少闪烁）
        self._left_widget.begin_batch()
        self._middle_widget.begin_batch()
        self._right_widget.begin_batch()
        try:
            self._left_widget.clear_all_geometries()
            self._middle_widget.clear_all_geometries()
            self._right_widget.clear_all_geometries()
        finally:
            self._left_widget.end_batch()
            self._middle_widget.end_batch()
            self._right_widget.end_batch()

        # 7. 清空轨迹历史
        self._track_history.clear()

        # 8. 重置seeking标志
        self._controller.is_seeking_backward = False

        # 9. 重置算法状态（切换到任何模式都重置，保证状态一致）
        self._tracking_core.reset()

        # 10. 清除帧缓存和任务队列
        self._worker.clear_cache()
        self._worker.clear_queue()

        # 11. 重新显示当前帧（不刷新，只是重新绘制）
        if self._controller.total_frames > 0:
            current = self._controller.current_frame
            self._enqueue_frame_task(current)
            log_info(ErrorCodeManager.UI_DIR_LOADED, f"Reload frame {current}", "MainWindow")

        # 12. 更新 UI 提示
        mode_text = "预览" if new_mode == 'preview' else "跟踪"
        self._update_status(f"模式已切换: {mode_text}")

        logger.info(f"Mode changed to: {new_mode}")

    def _on_playback_state_changed(self, state: PlaybackState):
        """播放状态变化回调"""
        if state == PlaybackState.IDLE:
            self._control_panel.set_play_state(False)
        elif state == PlaybackState.PLAYING:
            self._control_panel.set_play_state(True)

    # ========== 辅助方法 ==========

    def _enqueue_frame_task(self, frame_id: int, priority: int = 0):
        """发送帧任务到工作线程"""
        file_path = self._controller.get_file_path(frame_id)
        if not file_path:
            self._show_error(f"无效的帧序号: {frame_id}")
            return

        task = Task(
            frame_id=frame_id,
            file_path=file_path,
            mode=self._controller.mode,
            timestamp=frame_id * 0.5,  # DT=0.5秒，与 DetectConfig.h 一致
            priority=priority,
            generation=self._generation
        )

        if not self._worker.enqueue_task(task):
            self._show_error("任务队列已满，请稍后重试")

    def _show_error(self, message: str):
        """显示错误信息"""
        self._status_bar.showMessage(f"错误: {message}")
        logger.error(message)

    def _update_status(self, text: str):
        """更新状态文本"""
        self._status_bar.showMessage(text)

    # ========== 窗口事件 ==========

    def closeEvent(self, event):
        """窗口关闭事件"""
        # 停止播放
        self._stop_playback()

        # 停止工作线程
        if self._worker:
            self._worker.stop()
            # 等待线程结束，增加等待时间至3秒，确保资源正确释放
            if not self._worker.wait(3000):
                logger.warning("Worker thread did not finish within 3 seconds, terminating...")
                self._worker.terminate()
                self._worker.wait(1000)  # 终止后再等待1秒

        # 关闭算法
        self._tracking_core.shutdown()

        # 清理3D视图
        if self._left_widget:
            self._left_widget.cleanup()
        if self._middle_widget:
            self._middle_widget.cleanup()
        if self._right_widget:
            self._right_widget.cleanup()

        # 保存配置
        self._config_manager.save()

        logger.info("MainWindow closed")
        event.accept()
