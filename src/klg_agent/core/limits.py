"""导入与分块相关的固定限制常量。

前后端各维护一份展示常量；服务端错误信息以本文件为准。
"""

from __future__ import annotations

MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
MAX_PAGES = 650
MAX_TITLE_LENGTH = 120
CHUNK_SIZE_TOKENS = 800
CHUNK_OVERLAP_TOKENS = 100
EMBEDDING_BATCH_SIZE = 64
VECTOR_UPSERT_BATCH_SIZE = 128
SIMILARITY_CANDIDATE_LIMIT = 60
SIMILARITY_MAX_MATCHES = 3

# 解析/分块产物版本；版本变化时旧 extracted 产物不再复用。
PARSER_VERSION = "pdf-parser-v1"
CHUNKER_VERSION = "structure-chunker-v1"
