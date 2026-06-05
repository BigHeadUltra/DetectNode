"""
日志系统模块

提供统一的日志配置和安全执行器，参考 ui.md 第9.2-9.3节。
"""

import logging
from datetime import datetime


def setup_logger(name: str, log_file: str = None) -> logging.Logger:
    """
    配置日志系统

    Output:
    - 控制台 (INFO level)
    - 文件 (DEBUG level, 可选)
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 控制台 Handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # 文件 Handler (可选)
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(message)s'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger


# 全局 Logger
logger = setup_logger('PointCloudPlayer')


class SafeExecutor:
    """
    安全执行器 - 确保异常不会导致崩溃

    Usage:
        with SafeExecutor("load_pcd") as safe:
            result = risky_operation()
        if safe.failed:
            handle_error(safe.error)
    """

    def __init__(self, operation_name: str):
        self.operation = operation_name
        self.error = None
        self.failed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.failed = True
            self.error = f"[{self.operation}] {exc_type.__name__}: {exc_val}"
            logger.error(self.error)
            return True  # 吞掉异常，转换为错误标志
        return False
