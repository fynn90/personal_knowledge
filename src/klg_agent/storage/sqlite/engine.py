"""SQLite 异步连接、会话与表结构初始化。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from klg_agent.storage.sqlite.orm import Base


class Database:
    """封装应用 SQLite 引擎、会话工厂与本地表初始化。"""

    def __init__(self, url: str) -> None:
        """创建异步引擎与会话工厂。

        Args:
            url: SQLAlchemy 异步 URL，例如
                ``sqlite+aiosqlite:////Users/name/.klgagent/data/app.db``。
        """
        self._engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self._engine, expire_on_commit=False
        )

    @property
    def engine(self) -> AsyncEngine:
        """返回底层异步引擎，供仓储与测试使用。"""
        return self._engine

    def session(self) -> AsyncSession:
        """创建一个独立会话；调用方负责提交与关闭。"""
        return self._session_factory()

    async def configure(self) -> None:
        """设置 WAL 与忙等待，并创建缺失的业务表。"""
        async with self._engine.begin() as connection:
            await connection.execute(text("PRAGMA journal_mode=WAL"))
            await connection.execute(text("PRAGMA busy_timeout=5000"))
            await connection.run_sync(Base.metadata.create_all)

    async def ping(self) -> None:
        """执行 ``SELECT 1`` 验证数据库连接。

        Raises:
            sqlalchemy.exc.SQLAlchemyError: 数据库无法连接时由驱动抛出。
        """
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    @asynccontextmanager
    async def connected(self) -> AsyncIterator[AsyncSession]:
        """提供自动提交/回滚的短会话上下文。"""
        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        """关闭连接池；应在应用退出时调用。"""
        await self._engine.dispose()
