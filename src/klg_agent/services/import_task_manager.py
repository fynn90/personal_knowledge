"""进程内导入任务管理：单任务约束、取消与待确认门控。"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from klg_agent.domain.document import ModelConfigSnapshot
from klg_agent.services.indexing_service import IndexingService

logger = logging.getLogger(__name__)


class _DecisionGate:
    """待确认任务的继续/取消同步点。"""

    def __init__(self) -> None:
        """在事件循环上创建一个一次性的 Future。"""
        self._future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()

    async def wait(self) -> bool:
        """等待用户决策；True 继续，False 取消。"""
        return await self._future

    def resolve(self, continue_import: bool) -> bool:
        """写入决策；重复写入返回 False。"""
        if self._future.done():
            return False
        self._future.set_result(continue_import)
        return True

    @property
    def resolved(self) -> bool:
        """是否已有决策。"""
        return self._future.done()


class ImportTaskManager:
    """持有后台导入任务与待确认门控。"""

    def __init__(self, indexing_service: IndexingService) -> None:
        """绑定导入流水线服务。

        Args:
            indexing_service: 执行导入流水线的服务。
        """
        self._indexing_service = indexing_service
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._gates: dict[str, _DecisionGate] = {}
        self._lock = asyncio.Lock()

    @property
    def has_active_task(self) -> bool:
        """是否存在处理中/待确认任务。"""
        return bool(self._tasks)

    async def start(
        self, document_id: str, snapshot: ModelConfigSnapshot
    ) -> bool:
        """启动导入任务。

        Args:
            document_id: 文档 ID。
            snapshot: 任务创建时的模型配置快照。

        Returns:
            bool: 启动成功返回 True；已有活动任务时返回 False。
        """
        async with self._lock:
            if self._tasks:
                return False
            gate = _DecisionGate()
            self._gates[document_id] = gate
            task = asyncio.create_task(
                self._run(document_id, snapshot, gate),
                name=f"import-{document_id}",
            )
            self._tasks[document_id] = task
            return True

    async def _run(
        self,
        document_id: str,
        snapshot: ModelConfigSnapshot,
        gate: _DecisionGate,
    ) -> None:
        """执行任务并在结束后清理登记表。"""
        try:
            await self._indexing_service.run(document_id, snapshot, gate)
        finally:
            async with self._lock:
                if self._tasks.get(document_id) is asyncio.current_task():
                    self._tasks.pop(document_id, None)
                    self._gates.pop(document_id, None)

    def decide(self, document_id: str, continue_import: bool) -> bool:
        """写入待确认决策。

        Returns:
            bool: 任务处于待确认且成功写入时返回 True。
        """
        gate = self._gates.get(document_id)
        if gate is None or gate.resolved:
            return False
        return gate.resolve(continue_import)

    async def wait_finished(self, document_id: str) -> None:
        """等待任务结束；任务不存在或已结束立即返回。"""
        task = self._tasks.get(document_id)
        if task is None:
            return
        with contextlib.suppress(asyncio.CancelledError):
            await task

    async def cancel(self, document_id: str) -> None:
        """取消并等待指定任务结束。"""
        task = self._tasks.get(document_id)
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001 - 取消后的异常无需上报
            logger.info("导入任务已取消 document_id=%s", document_id)

    async def shutdown(self) -> None:
        """取消所有后台任务；状态由下次启动恢复逻辑兜底。"""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
