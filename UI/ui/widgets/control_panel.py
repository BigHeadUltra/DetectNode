"""
控制面板模块

参考 ui.md 第7.1节，提供用户交互控件（按钮、滑块、复选框等）。
"""

import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from utils.logger import logger

# PointProcess 相对路径（相对于 widgets 目录，需要往上3级到 DetectNode）
POINT_PROCESS_REL_PATH = os.path.join('..', '..', '..', 'PointProcess')


class ControlPanel(QWidget):
    """
    控制面板 - 用户交互控件

    包含：
    - 目录选择
    - 帧滑块
    - 播放/暂停/停止按钮
    - 累积模式复选框
    - 模式切换单选按钮
    - 帧计数标签
    """

    # 信号定义
    signal_dir_selected = pyqtSignal(str)       # 目录选择
    signal_frame_changed = pyqtSignal(int)      # 帧改变
    signal_play_clicked = pyqtSignal()          # 播放点击
    signal_pause_clicked = pyqtSignal()         # 暂停点击
    signal_mode_changed = pyqtSignal(str)       # 模式切换

    def __init__(self, parent=None):
        super().__init__(parent)

        # 内部状态
        self._is_playing = False
        self._is_slider_pressed = False

        # UI组件
        self._btn_select_dir: QPushButton = None
        self._label_dir_path: QLabel = None
        self._slider_frame: QSlider = None
        self._btn_play: QPushButton = None
        self._btn_pause: QPushButton = None
        self._radio_preview: QRadioButton = None
        self._radio_tracking: QRadioButton = None
        self._label_frame: QLabel = None
        self._label_status: QLabel = None

        # 初始化UI
        self._setup_ui()
        self._connect_signals()

    def _setup_ui(self):
        """构建UI布局"""
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # ===== 目录选择组 =====
        group_dir = QGroupBox("目录选择")
        dir_layout = QHBoxLayout(group_dir)

        self._btn_select_dir = QPushButton("选择目录")
        self._btn_select_dir.setObjectName("btnPrimary")
        self._btn_select_dir.setFixedWidth(100)
        dir_layout.addWidget(self._btn_select_dir)

        self._label_dir_path = QLabel("未选择目录")
        self._label_dir_path.setObjectName("labelStatus")
        self._label_dir_path.setWordWrap(True)
        dir_layout.addWidget(self._label_dir_path, stretch=1)

        main_layout.addWidget(group_dir)

        # ===== 帧控制组 =====
        group_frame = QGroupBox("帧控制")
        frame_layout = QVBoxLayout(group_frame)

        # 帧滑块
        slider_layout = QHBoxLayout()
        self._slider_frame = QSlider(Qt.Horizontal)
        self._slider_frame.setMinimum(0)
        self._slider_frame.setMaximum(0)
        self._slider_frame.setValue(0)
        self._slider_frame.setTickPosition(QSlider.TicksBelow)
        self._slider_frame.setTickInterval(10)
        slider_layout.addWidget(self._slider_frame)

        self._label_frame = QLabel("0 / 0")
        self._label_frame.setObjectName("labelFrame")
        self._label_frame.setFixedWidth(80)
        self._label_frame.setAlignment(Qt.AlignCenter)
        slider_layout.addWidget(self._label_frame)

        frame_layout.addLayout(slider_layout)

        # 播放控制按钮
        btn_layout = QHBoxLayout()

        self._btn_play = QPushButton("播放")
        self._btn_play.setObjectName("btnPlay")
        self._btn_play.setEnabled(False)
        btn_layout.addWidget(self._btn_play)

        self._btn_pause = QPushButton("暂停")
        self._btn_pause.setObjectName("btnPause")
        self._btn_pause.setEnabled(False)
        btn_layout.addWidget(self._btn_pause)

        btn_layout.addStretch()
        frame_layout.addLayout(btn_layout)

        main_layout.addWidget(group_frame)

        # ===== 显示选项组 =====
        group_display = QGroupBox("显示选项")
        display_layout = QVBoxLayout(group_display)

        # 模式切换
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("模式:"))

        self._radio_preview = QRadioButton("预览")
        self._radio_preview.setChecked(True)
        self._radio_preview.setToolTip("仅显示原始点云")
        mode_layout.addWidget(self._radio_preview)

        self._radio_tracking = QRadioButton("跟踪")
        self._radio_tracking.setToolTip("显示跟踪算法结果")
        mode_layout.addWidget(self._radio_tracking)

        mode_layout.addStretch()
        display_layout.addLayout(mode_layout)

        main_layout.addWidget(group_display)

        # ===== 状态显示 =====
        self._label_status = QLabel("就绪")
        self._label_status.setObjectName("labelStatus")
        main_layout.addWidget(self._label_status)

        main_layout.addStretch()

    def _connect_signals(self):
        """连接内部信号"""
        # 目录选择
        self._btn_select_dir.clicked.connect(self._on_select_dir)

        # 帧滑块
        self._slider_frame.sliderPressed.connect(self._on_slider_pressed)
        self._slider_frame.sliderReleased.connect(self._on_slider_released)
        self._slider_frame.valueChanged.connect(self._on_slider_value_changed)

        # 播放控制
        self._btn_play.clicked.connect(self._on_play_clicked)
        self._btn_pause.clicked.connect(self._on_pause_clicked)

        # 显示选项
        self._radio_preview.toggled.connect(
            lambda checked: self.signal_mode_changed.emit('preview') if checked else None
        )
        self._radio_tracking.toggled.connect(
            lambda checked: self.signal_mode_changed.emit('play') if checked else None
        )

    # ========== 公共API ==========

    def set_frame_range(self, min_frame: int, max_frame: int):
        """设置帧范围"""
        self._slider_frame.setMinimum(min_frame)
        self._slider_frame.setMaximum(max_frame)
        self._update_frame_label()

    def set_frame_position(self, frame_id: int):
        """设置帧位置（不触发信号）"""
        self._slider_frame.blockSignals(True)
        self._slider_frame.setValue(frame_id)
        self._slider_frame.blockSignals(False)
        self._update_frame_label()

    def update_frame_display(self, frame_id: int):
        """更新帧显示（触发信号）"""
        if not self._is_slider_pressed:
            self._slider_frame.blockSignals(True)
            self._slider_frame.setValue(frame_id)
            self._slider_frame.blockSignals(False)
        self._update_frame_label()

    def set_play_state(self, is_playing: bool):
        """设置播放状态"""
        self._is_playing = is_playing
        self._btn_play.setEnabled(not is_playing)
        self._btn_pause.setEnabled(is_playing)

    def set_busy(self, is_busy: bool):
        """设置忙碌状态（禁用敏感控件）"""
        self._btn_select_dir.setEnabled(not is_busy)
        self._btn_play.setEnabled(not is_busy and not self._is_playing)
        self._btn_pause.setEnabled(not is_busy and self._is_playing)

    def set_mode(self, mode: str):
        """设置模式"""
        if mode == 'preview':
            self._radio_preview.setChecked(True)
        elif mode == 'play':
            self._radio_tracking.setChecked(True)

    def get_selected_directory(self) -> str:
        """获取当前选择的目录"""
        return self._label_dir_path.text()

    # ========== 内部方法 ==========

    def _update_frame_label(self):
        """更新帧计数标签"""
        current = self._slider_frame.value()
        total = self._slider_frame.maximum()
        self._label_frame.setText(f"{current} / {total}")

    def _get_initial_dir(self) -> str:
        """获取目录选择对话框的初始路径"""
        # 计算 PointProcess 绝对路径（相对于 control_panel.py）
        current_dir = os.path.dirname(os.path.abspath(__file__))
        point_process_dir = os.path.normpath(
            os.path.join(current_dir, POINT_PROCESS_REL_PATH)
        )
        if os.path.isdir(point_process_dir):
            return point_process_dir
        return ""

    def _resolve_output_dir(self, selected_dir: str) -> str:
        """
        智能解析目录路径：
        - 如果选择的是场景目录（如 三圆周运动），自动补齐 output
        - 如果选择的已经是 output 目录，直接使用
        """
        # 检查是否已经是 output 目录
        if os.path.basename(selected_dir).lower() == 'output':
            # 检查目录下是否有 .pcd 文件
            pcd_files = [f for f in os.listdir(selected_dir)
                        if f.lower().endswith('.pcd')]
            if pcd_files:
                return selected_dir

        # 检查是否有 output 子目录
        output_dir = os.path.join(selected_dir, 'output')
        if os.path.isdir(output_dir):
            # 检查 output 目录下是否有 .pcd 文件
            pcd_files = [f for f in os.listdir(output_dir)
                        if f.lower().endswith('.pcd')]
            if pcd_files:
                return output_dir

        # 直接使用选择的目录
        return selected_dir

    def _on_select_dir(self):
        """目录选择按钮点击"""
        initial_dir = self._get_initial_dir()

        dir_path = QFileDialog.getExistingDirectory(
            self,
            "选择点云目录（可选场景目录或output目录）",
            initial_dir,
            QFileDialog.ShowDirsOnly
        )

        if dir_path:
            # 智能解析路径（自动补齐 output）
            resolved_path = self._resolve_output_dir(dir_path)

            self._label_dir_path.setText(resolved_path)
            self._label_dir_path.setToolTip(resolved_path)
            self.signal_dir_selected.emit(resolved_path)
            logger.info(f"Directory selected: {dir_path} -> resolved: {resolved_path}")

    def _on_slider_pressed(self):
        """滑块按下"""
        self._is_slider_pressed = True

    def _on_slider_released(self):
        """滑块释放"""
        self._is_slider_pressed = False
        frame_id = self._slider_frame.value()
        self.signal_frame_changed.emit(frame_id)
        logger.debug(f"Frame slider released at {frame_id}")

    def _on_slider_value_changed(self, value: int):
        """滑块值改变"""
        self._update_frame_label()

        # 如果是用户拖拽（滑块按下），实时更新
        if self._is_slider_pressed:
            self.signal_frame_changed.emit(value)

    def _on_play_clicked(self):
        """播放按钮点击"""
        self._is_playing = True
        self.set_play_state(True)
        self.signal_play_clicked.emit()
        logger.debug("Play button clicked")

    def _on_pause_clicked(self):
        """暂停按钮点击"""
        self._is_playing = False
        self.set_play_state(False)
        self.signal_pause_clicked.emit()
        logger.debug("Pause button clicked")

    def update_status(self, text: str):
        """更新状态文本"""
        self._label_status.setText(text)
