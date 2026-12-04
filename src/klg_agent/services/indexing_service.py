"""索引任务服务（v1 占位）。

后续实现：解析 → 清洗 → 切片 → Embedding → Qdrant 入库、索引版本切换、
失败清理与重启恢复。依赖 DocumentProcessor、EmbeddingProvider、VectorStore
等端口，不直接依赖具体实现。
"""
