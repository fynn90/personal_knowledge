"""应用数据目录与运行时路径解析。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_HOME_ENV = "KLG_AGENT_HOME"
DEFAULT_HOME = Path.home() / ".klgagent"


@dataclass(frozen=True)
class AppPaths:
    """描述 klgAgent 本地数据目录中的固定路径。"""

    home: Path
    config_dir: Path
    config_file: Path
    data_dir: Path
    logs_dir: Path
    run_dir: Path
    log_file: Path
    pid_file: Path
    database_file: Path
    static_dir: Path
    documents_dir: Path
    extracted_dir: Path
    qdrant_dir: Path
    tmp_dir: Path

    @classmethod
    def resolve(cls, home: str | Path | None = None) -> AppPaths:
        """解析应用目录。

        Args:
            home: 显式指定的数据根目录；为空时读取 ``KLG_AGENT_HOME``，
                仍为空则使用 ``~/.klgagent``。

        Returns:
            AppPaths: 全部路径均已展开并解析为绝对路径的目录集合。
        """
        raw_home = home or os.environ.get(APP_HOME_ENV) or DEFAULT_HOME
        root = Path(raw_home).expanduser().resolve()
        package_root = Path(__file__).resolve().parent.parent
        return cls(
            home=root,
            config_dir=root / "config",
            config_file=root / "config" / "config.yaml",
            data_dir=root / "data",
            logs_dir=root / "logs",
            run_dir=root / "run",
            log_file=root / "logs" / "app.log",
            pid_file=root / "run" / "klgagent.pid",
            database_file=root / "data" / "app.db",
            static_dir=package_root / "api" / "static",
            documents_dir=root / "data" / "documents",
            extracted_dir=root / "data" / "extracted",
            qdrant_dir=root / "data" / "qdrant",
            tmp_dir=root / "data" / "tmp",
        )

    def ensure(self) -> None:
        """创建运行所需目录，并收紧本地数据目录权限。"""
        directories = (
            self.config_dir,
            self.data_dir,
            self.logs_dir,
            self.run_dir,
            self.documents_dir,
            self.extracted_dir,
            self.qdrant_dir,
            self.tmp_dir,
        )
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
        try:
            self.home.chmod(0o700)
            self.config_dir.chmod(0o700)
            # 文档与向量目录只允许当前用户访问。
            for directory in (
                self.documents_dir,
                self.extracted_dir,
                self.qdrant_dir,
                self.tmp_dir,
            ):
                directory.chmod(0o700)
        except OSError:
            # 只读挂载等文件系统可能不支持 chmod，不影响后续读写。
            pass
