"""
点云播放与轨迹跟踪演示系统 - 主程序入口

用法:
    python main.py [--config CONFIG] [--dir DIR] [--algorithm ALGORITHM]

示例:
    python main.py
    python main.py --config config.json --dir /path/to/pcd
    python main.py --algorithm dummy
    python main.py --algorithm real --dir ../PointProcess/三圆周运动/output
"""

import os
import sys

# 确保 UI 目录在 sys.path 中（用于查找 C++ 扩展模块）
ui_dir = os.path.dirname(os.path.abspath(__file__))
if ui_dir not in sys.path:
    sys.path.insert(0, ui_dir)

# 必须在其他模块（特别是 open3d）之前导入 cluster_binding 和 track_binding，
# 否则两个 C++ 扩展库之间会发生符号冲突导致段错误
try:
    import cluster_binding  # noqa: F401
    print("[main.py] cluster_binding imported OK")
except ImportError as e:
    print(f"[main.py] cluster_binding import failed: {e}")

try:
    import track_binding  # noqa: F401
    print("[main.py] track_binding imported OK")
except ImportError as e:
    print(f"[main.py] track_binding import failed: {e}")

import argparse

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from core.interfaces import DummyTrackingCore
from ui.main_window import MainWindow
from utils.logger import logger


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="点云播放与轨迹跟踪演示系统"
    )

    parser.add_argument(
        '--config',
        type=str,
        default='config.json',
        help='配置文件路径 (默认: config.json)'
    )

    parser.add_argument(
        '--dir',
        type=str,
        default=None,
        help='初始加载的点云目录'
    )

    parser.add_argument(
        '--algorithm',
        type=str,
        default='real',
        choices=['dummy', 'real'],
        help='跟踪算法 (默认: real)'
    )

    parser.add_argument(
        '--csv-output-dir',
        type=str,
        default='trackRptResult',
        help='CSV输出目录 (默认: trackRptResult)'
    )

    return parser.parse_args()


def create_algorithm(algorithm_name: str, config: dict = None):
    """创建算法实例"""
    config = config or {}

    if algorithm_name == 'dummy':
        return DummyTrackingCore()
    elif algorithm_name == 'real':
        from core.algorithms.real_tracking_core import RealTrackingCore
        return RealTrackingCore(
            eps=config.get('eps', 2.0),
            min_pts=config.get('min_pts', 5),
            csv_output_dir=config.get('csv_output_dir', 'trackRptResult')
        )
    else:
        logger.warning(f"Unknown algorithm: {algorithm_name}, using dummy")
        return DummyTrackingCore()


def main():
    """主函数"""
    # 1. 解析参数
    args = parse_args()

    # 2. 配置日志
    logger.info("=" * 50)
    logger.info("点云播放与轨迹跟踪演示系统启动")
    logger.info("=" * 50)

    # 3. 创建算法实例
    algorithm_config = {
        'eps': 2.0,
        'min_pts': 5,
        'csv_output_dir': args.csv_output_dir
    }
    algorithm = create_algorithm(args.algorithm, algorithm_config)
    logger.info(f"Algorithm: {algorithm.get_info()['name']}")

    # 4. 创建 QApplication
    # 设置高DPI支持
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("点云播放器")
    app.setApplicationVersion("1.0.0")

    # 5. 创建主窗口
    config_path = args.config
    if not os.path.exists(config_path):
        # 尝试在脚本目录下查找
        script_dir = os.path.dirname(os.path.abspath(__file__))
        config_path = os.path.join(script_dir, 'config.json')

    window = MainWindow(
        tracking_core=algorithm,
        config_path=config_path
    )

    # 6. 显示窗口
    window.show()

    # 7. 如果指定了目录，自动加载
    if args.dir:
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(100, lambda: window._on_dir_selected(args.dir))

    logger.info("Application started")

    # 8. 运行事件循环
    exit_code = app.exec_()

    logger.info(f"Application exited with code {exit_code}")
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
