"""日志初始化与文件轮转。"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from klg_agent.core.paths import AppPaths

_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_CONFIGURED = False


def configure_logging(paths: AppPaths, level: str = "INFO") -> None:
    """配置控制台与文件日志。

    Args:
        paths: 应用数据目录，用于确定日志文件位置。
        level: 日志级别名称，默认 INFO。

    Notes:
        重复调用不会重复添加 handler，便于 CLI 与测试复用。
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    root = logging.getLogger()
    root.setLevel(level.upper())
    formatter = logging.Formatter(_LOG_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(
        paths.log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    _CONFIGURED = True
