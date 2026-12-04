"""评估接口（v1 占位）。"""

from __future__ import annotations

from fastapi import APIRouter

from klg_agent.core.errors import FeatureNotAvailableError

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("/runs")
async def create_evaluation_run() -> None:
    """触发评估（v1 占位）。"""
    raise FeatureNotAvailableError("RAG 评估")


@router.get("/runs/{run_id}")
async def get_evaluation_run(run_id: str) -> None:
    """查看评估运行（v1 占位）。"""
    raise FeatureNotAvailableError("RAG 评估")
