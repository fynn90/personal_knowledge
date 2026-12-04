"""SQLite 异步连接管理。"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


class Database:
    """封装应用 SQLite 引擎的创建、探活与释放。"""

    def __init__(self, url: str) -> None:
        """创建异步引擎。

        Args:
            url: SQLAlchemy 异步 URL，例如
                ``sqlite+aiosqlite:////Users/name/.klgagent/data/app.db``。
        """
        self._engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)

    async def ping(self) -> None:
        """执行 ``SELECT 1`` 验证数据库连接。

        Raises:
            sqlalchemy.exc.SQLAlchemyError: 数据库无法连接时由驱动抛出。
        """
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def dispose(self) -> None:
        """关闭连接池；应在应用退出时调用。"""
        await self._engine.dispose()
