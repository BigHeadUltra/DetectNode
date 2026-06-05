"""
日志码配置模块

定义系统级日志码，便于快速定位问题。
日志码格式: [模块缩写]-[序号]
- CORE: 核心算法模块 (0xxx)
- WORK: 工作线程模块 (1xxx)
- UI:   UI界面模块 (2xxx)
- MAIN: 主流程模块 (3xxx)
- TRACK: 航迹上报模块 (4xxx)

日志级别使用规范：
- DEBUG: 调试信息，生产环境默认关闭
- INFO: 关键流程节点，如初始化成功、模式切换
- WARNING: 可恢复的异常，如降级模式、队列满
- ERROR: 功能失败，如处理错误、文件未找到
- CRITICAL: 系统级故障，如模块导入失败、初始化失败
"""

from enum import Enum
from typing import Callable, Optional
from dataclasses import dataclass
from datetime import datetime
import os
import threading


class ErrorLevel(Enum):
    """错误级别"""
    DEBUG = "DEBUG"      # 调试信息
    INFO = "INFO"       # 一般信息
    WARNING = "WARNING" # 警告
    ERROR = "ERROR"     # 错误
    CRITICAL = "CRITICAL"  # 严重错误


@dataclass
class LogEntry:
    """日志条目"""
    timestamp: str
    code: str
    level: ErrorLevel
    message: str
    module: str


class ErrorCodeManager:
    """错误码管理器"""

    # CORE模块错误码 (0xxx)
    CORE_INIT_FAILED = ("CORE-0001", ErrorLevel.CRITICAL, "核心初始化失败")
    CORE_STATE_ERROR = ("CORE-0002", ErrorLevel.ERROR, "核心状态错误")
    CORE_PROCESS_FAILED = ("CORE-0003", ErrorLevel.ERROR, "帧处理失败")
    CORE_IMPORT_FAILED = ("CORE-0004", ErrorLevel.CRITICAL, "模块导入失败")
    CORE_RESET_FAILED = ("CORE-0005", ErrorLevel.WARNING, "核心重置失败")

    # WORK模块错误码 (1xxx)
    WORK_QUEUE_FULL = ("WORK-1001", ErrorLevel.WARNING, "任务队列已满")
    WORK_CANCEL = ("WORK-1002", ErrorLevel.INFO, "任务已取消")
    WORK_TIMEOUT = ("WORK-1003", ErrorLevel.WARNING, "任务处理超时")
    WORK_CACHE_CLEAR = ("WORK-1004", ErrorLevel.INFO, "帧缓存已清空")

    # UI模块错误码 (2xxx)
    UI_MODE_CHANGE = ("UI-2001", ErrorLevel.INFO, "模式切换")
    UI_PLAY_START = ("UI-2002", ErrorLevel.INFO, "播放开始")
    UI_PLAY_STOP = ("UI-2003", ErrorLevel.INFO, "播放停止")
    UI_DIR_LOADED = ("UI-2004", ErrorLevel.INFO, "目录加载成功")
    UI_DIR_FAILED = ("UI-2005", ErrorLevel.ERROR, "目录加载失败")

    # MAIN模块错误码 (3xxx)
    MAIN_INIT_SUCCESS = ("MAIN-3001", ErrorLevel.INFO, "主流程初始化成功")
    MAIN_FRAME_PROCESSED = ("MAIN-3002", ErrorLevel.DEBUG, "帧处理完成")
    MAIN_REPORT_DATA = ("MAIN-3003", ErrorLevel.DEBUG, "收到上报数据")
    MAIN_NO_REPORT_DATA = ("MAIN-3004", ErrorLevel.DEBUG, "本帧无上报数据")

    # TRACK模块错误码 (4xxx) - 航迹上报相关
    TRACK_REPORT_RECEIVED = ("TRACK-4003", ErrorLevel.DEBUG, "收到上报回调")
    TRACK_STATE_PROMOTION = ("TRACK-4004", ErrorLevel.DEBUG, "航迹状态提升")
    TRACK_OBJECT_CREATED = ("TRACK-4005", ErrorLevel.DEBUG, "创建TrackedObject")

    def __init__(self, log_file_path: Optional[str] = None):
        """
        初始化日志管理器

        Args:
            log_file_path: 日志文件路径，默认保存在 UI/logs/ui.log
        """
        if log_file_path is None:
            log_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'logs')
            os.makedirs(log_dir, exist_ok=True)
            log_file_path = os.path.join(log_dir, 'ui.log')

        self._log_file = log_file_path
        self._lock = threading.Lock()
        self._callbacks: list = []

    def log(self, code_tuple: tuple, message: str = "", module: str = ""):
        """
        记录日志

        Args:
            code_tuple: 错误码元组，如 ErrorCodeManager.CORE_INIT_FAILED
            message: 附加消息
            module: 调用模块名称
        """
        code, level, default_msg = code_tuple
        full_message = f"{default_msg}" if not message else f"{default_msg}: {message}"

        entry = LogEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            code=code,
            level=level,
            message=full_message,
            module=module
        )

        # 线程安全写入
        with self._lock:
            self._write_to_file(entry)
            self._notify_callbacks(entry)

    def _write_to_file(self, entry: LogEntry):
        """写入日志文件"""
        try:
            with open(self._log_file, 'a', encoding='utf-8') as f:
                f.write(
                    f"[{entry.timestamp}] [{entry.level.value}] [{entry.code}] "
                    f"[{entry.module}] {entry.message}\n"
                )
        except Exception as e:
            print(f"Failed to write log: {e}")

    def _notify_callbacks(self, entry: LogEntry):
        """通知回调"""
        for callback in self._callbacks:
            try:
                callback(entry)
            except Exception:
                pass

    def add_callback(self, callback: Callable[[LogEntry], None]):
        """添加日志回调（用于UI实时显示）"""
        self._callbacks.append(callback)


# 全局实例
error_logger = ErrorCodeManager()


# 便捷函数
def log_error(code: tuple, message: str = "", module: str = ""):
    """记录错误日志"""
    error_logger.log(code, message, module)


def log_info(code: tuple, message: str = "", module: str = ""):
    """记录信息日志"""
    error_logger.log(code, message, module)


def log_warning(code: tuple, message: str = "", module: str = ""):
    """记录警告日志"""
    error_logger.log(code, message, module)


def log_debug(code: tuple, message: str = "", module: str = ""):
    """记录调试日志"""
    error_logger.log(code, message, module)
