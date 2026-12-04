"""SQLAlchemy 声明基类。

v1 暂无业务表；后续 documents、document_indexes、conversations、
messages、rag_traces、evaluation_runs 等 ORM 模型继承此基类。
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""
