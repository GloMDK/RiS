from dataclasses import dataclass, field
from typing import Optional, List
import time

@dataclass
class Article:
    title: str
    content: str
    id: Optional[str] = None          # сервер сгенерирует сам
    tags: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


@dataclass
class Chunk:
    id: str
    article_id: str
    chunk_index: int
    text: str
    embedding: Optional[List[float]] = None  # вектор после нормализации