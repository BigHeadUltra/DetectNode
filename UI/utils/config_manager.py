"""
配置管理模块

参考 ui.md 第10.1-10.2节，支持JSON持久化、默认值合并、dot-notation访问。
"""

import json
from pathlib import Path
from typing import Any, Dict

from utils.logger import logger


class ConfigManager:
    """
    配置管理器

    Features:
    - JSON 文件持久化
    - 默认值合并
    - 运行时修改（可选保存）
    - dot-notation 键访问
    """

    DEFAULT_CONFIG = {
        "application": {
            "name": "PointCloud Player",
            "version": "1.0.0",
            "language": "zh_CN"
        },
        "view": {
            "background_color": [1.0, 1.0, 1.0],
            "show_coordinate_system": True,
            "coordinate_system_size": 1.0,
            "show_ground_grid": True,
            "ground_grid_size": 50.0,
            "grid_divisions": 20,
            "default_fov": 60.0
        },
        "point_cloud": {
            "default_point_size": 2.0,
            "left_cloud_color": [0.1, 0.1, 0.1],
            "use_height_gradient": False,
            "auto_downsample_threshold": 100000
        },
        "tracking": {
            "show_uid_labels": True,
            "label_font_size": 16,
            "tracked_point_size": 3.0,
            "show_trajectory_lines": True,
            "trajectory_line_width": 2.0,
            "color_scheme": "hsv"
        },
        "performance": {
            "pcd_cache_size_mb": 500,
            "max_accumulated_frames": 300,
            "downsample_threshold": 100,
            "target_fps": 30,
            "worker_queue_size": 100
        },
        "behavior": {
            "loop_playback": False,
            "auto_load_last_directory": True,
            "confirm_on_backward_seek": True,
            "accumulate_on_seek_strategy": "disable",
            "screenshot_shortcut": "Ctrl+S"
        }
    }

    def __init__(self, config_path: str = "config.json"):
        self._path = Path(config_path)
        self._config = self._deep_merge({}, self.DEFAULT_CONFIG)
        self._load()

    def _load(self):
        """加载配置文件（如果存在）"""
        if self._path.exists():
            try:
                with open(self._path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                self._deep_merge(self._config, user_config)
                logger.info(f"Config loaded from: {self._path}")
            except Exception as e:
                logger.warning(f"Failed to load config: {e}")

    def save(self):
        """保存当前配置到文件"""
        try:
            with open(self._path, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=4, ensure_ascii=False)
            logger.info(f"Config saved to: {self._path}")
        except Exception as e:
            logger.error(f"Failed to save config: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号分隔的嵌套键）

        Example:
            config.get('view.background_color')
            config.get('performance.max_accumulated_frames', 200)
        """
        # 防御性编程：检查key有效性
        if not key or not isinstance(key, str):
            return default
        
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def set(self, key: str, value: Any):
        """设置配置值"""
        keys = key.split('.')
        target = self._config
        for k in keys[:-1]:
            if k not in target or not isinstance(target[k], dict):
                target[k] = {}
            target = target[k]
        target[keys[-1]] = value

    @property
    def config(self) -> dict:
        """返回完整配置字典的只读引用"""
        return self._config

    @staticmethod
    def _deep_merge(base: dict, override: dict) -> dict:
        """深度合并两个字典"""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) \
                    and isinstance(value, dict):
                ConfigManager._deep_merge(base[key], value)
            else:
                base[key] = value
        return base
