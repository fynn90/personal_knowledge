"""文档解析器的公共契约。

``ParsedBlock`` 已迁移到 ``klg_agent.domain.document``，这里保留兼容导出与
解析器基类，避免旧引用失效。
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from klg_agent.domain.document import ParsedBlock

__all__ = ["BaseParser", "ParsedBlock"]


class BaseParser(ABC):
    """所有文件格式解析器的基类。"""

    @abstractmethod
    def parse(self, file_path: str) -> list[ParsedBlock]:
        """把文件解析为有序文本块。

        Args:
            file_path: 服务端生成的文件路径，不接受客户端直接传入的任意路径。

        Returns:
            按原始文档顺序排列的文本块列表。
        """
        raise NotImplementedError
