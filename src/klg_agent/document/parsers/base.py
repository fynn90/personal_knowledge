"""文档解析器的公共契约与中间结构。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ParsedBlock:
    """解析后的结构化文本块。

    该结构是 Parser 与 Chunker 之间的稳定契约，保留页码、章节与顺序，
    供切片、目录和引用定位使用。
    """

    content: str
    page_number: int | None = None
    section_title: str | None = None
    section_level: int | None = None
    block_type: str = "paragraph"
    order: int = 0


class BaseParser(ABC):
    """所有文件格式解析器的基类。"""

    @abstractmethod
    def parse(self, file_path: str) -> list[ParsedBlock]:
        """把文件解析为有序文本块。

        Args:
            file_path: 服务端生成的文件路径，不接受客户端直接传入的任意路径。

        Returns:
            按原始文档顺序排列的文本块列表。

        Raises:
            NotImplementedError: 子类必须实现该方法。
            后续实现可抛出具体的解析异常，例如扫描件不支持。
        """
        raise NotImplementedError
