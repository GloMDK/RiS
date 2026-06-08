import uuid
import json
import asyncio
from typing import List, Optional, Tuple
import redis.asyncio as redis
from redis.commands.search.field import VectorField, TextField, NumericField, TagField
from redis.commands.search.indexDefinition import IndexDefinition, IndexType
from redis.commands.search.query import Query
import numpy as np

from .config import (
    REDIS_HOST, REDIS_PORT, REDIS_DB,
    INDEX_NAME, VECTOR_DIM, HNSW_M, EF_CONSTRUCTION, EF_RUNTIME,
    SIMILARITY_THRESHOLD, TOP_K_RETRIEVAL
)
from .models import Article, Chunk

class ArticleRepository:
    """Репозиторий для работы со статьями (хеш в Redis)."""
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    def _article_key(self, article_id: str) -> str:
        return f"article:{article_id}"

    def _parse_article(self, article_id: str, data: dict) -> Article:
        tags = json.loads(data.get("tags", "[]"))
        return Article(
            id=article_id,
            title=data.get("title", ""),
            content=data.get("content", ""),
            tags=tags,
            created_at=float(data.get("created_at", 0)),
            updated_at=float(data.get("updated_at", 0))
        )

    async def save_article(self, article: Article) -> str:
        if not article.id:
            article.id = uuid.uuid4().hex
        key = self._article_key(article.id)
        article.updated_at = asyncio.get_event_loop().time()
        await self.redis.hset(key, mapping={
            "title": article.title,
            "content": article.content,
            "tags": json.dumps(article.tags),
            "created_at": str(article.created_at),
            "updated_at": str(article.updated_at)
        })
        return article.id

    async def get_article(self, article_id: str) -> Optional[Article]:
        key = self._article_key(article_id)
        data = await self.redis.hgetall(key)
        if not data:
            return None
        return self._parse_article(article_id, data)

    async def delete_article(self, article_id: str) -> bool:
        key = self._article_key(article_id)
        return bool(await self.redis.delete(key))

    async def list_articles(self, offset: int = 0, limit: int = 50) -> List[Article]:
        """Возвращает список статей с пагинацией (без сканирования всех ключей)."""
        cursor = 0
        articles = []
        while True:
            cursor, keys = await self.redis.scan(cursor, match="article:*", count=100)
            for key in keys:
                article_id = key.split(":")[1]
                data = await self.redis.hgetall(key)
                if data:
                    articles.append(self._parse_article(article_id, data))
            if cursor == 0:
                break
        articles.sort(key=lambda a: a.updated_at, reverse=True)
        return articles[offset:offset+limit]

    async def update_article(self, article_id: str, article: Article) -> bool:
        key = self._article_key(article_id)
        exists = await self.redis.exists(key)
        if not exists:
            return False
        article.id = article_id
        await self.save_article(article)
        return True


class IndexRepository:
    """Управление векторным индексом RediSearch."""
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    async def create_index_if_not_exists(self):
        # Проверяем существование индекса
        try:
            await self.redis.ft(INDEX_NAME).info()
            print(f"Index {INDEX_NAME} already exists.")
            return
        except:
            pass

        schema = (
            VectorField("embedding", "HNSW", {
                "TYPE": "FLOAT32",
                "DIM": VECTOR_DIM,
                "DISTANCE_METRIC": "COSINE",
                "M": HNSW_M,
                "EF_CONSTRUCTION": EF_CONSTRUCTION
            }),
            TextField("text", weight=1.0),
            TextField("article_id", weight=1.0),
            NumericField("chunk_index")
        )

        definition = IndexDefinition(prefix=["chunk:"], index_type=IndexType.HASH)
        await self.redis.ft(INDEX_NAME).create_index(schema, definition=definition)
        print(f"Index {INDEX_NAME} created successfully.")

    async def add_chunk(self, chunk: Chunk):
        key = f"chunk:{chunk.id}"
        # Вектор должен быть представлен как строка байтов (little-endian float32)
        embedding_bytes = np.array(chunk.embedding, dtype=np.float32).tobytes()
        await self.redis.hset(key, mapping={
            "embedding": embedding_bytes,
            "text": chunk.text,
            "article_id": chunk.article_id,
            "chunk_index": str(chunk.chunk_index)
        })

    async def delete_chunks_by_article(self, article_id: str):
        # Удаляем все чанки, принадлежащие статье, через поиск и последующее удаление
        try:
            query = f"@article_id:{article_id}"
            result = await self.redis.ft(INDEX_NAME).search(Query(query).return_fields("__key"))
            for doc in result.docs:
                await self.redis.delete(doc.id)
        except:
            pass  # ничего не найдено или индекс пуст

    async def search_similar(self, query_vector: List[float], k: int = TOP_K_RETRIEVAL) -> List[Tuple[str, float, str]]:
        """Возвращает список кортежей (text, score, article_id) для k ближайших чанков."""
        query_vector_bytes = np.array(query_vector, dtype=np.float32).tobytes()
        q = (
            Query(f"*=>[KNN {k} @embedding $vec AS score]")
            .return_fields("text", "article_id", "score")
            .sort_by("score")
            .dialect(2)
        )
        params = {"vec": query_vector_bytes}
        try:
            results = await self.redis.ft(INDEX_NAME).search(q, query_params=params)
        except Exception as e:
            print(f"Search error: {e}")
            return []
        chunks = []
        for doc in results.docs:
            text = doc.text
            score = float(doc.score)
            article_id = doc.article_id
            if score < SIMILARITY_THRESHOLD:
                continue
            chunks.append((text, score, article_id))
        return chunks[:k]