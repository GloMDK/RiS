import asyncio
from typing import List, Optional, Tuple
import numpy as np
from sentence_transformers import SentenceTransformer
from llama_cpp import Llama

from .config import (
    LLM_MODEL_PATH, LLM_CONTEXT_SIZE, LLM_THREADS,
    GENERATION_MAX_TOKENS, GENERATION_TEMPERATURE, GENERATION_TOP_P,
    GENERATION_REPEAT_PENALTY, TOP_K_RETRIEVAL
)
from .models import Article
from .repositories import ArticleRepository, IndexRepository

class EmbeddingService:
    """Сервис для получения эмбеддингов с помощью Sentence-BERT."""
    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"):
        self.model = SentenceTransformer(model_name)

    def encode_query(self, text: str) -> List[float]:
        embedding = self.model.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def encode_batch(self, texts: List[str]) -> List[List[float]]:
        embeddings = self.model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()


class LLMService:
    """Сервис генерации ответа с помощью локальной LLM (llama-cpp-python)."""
    def __init__(self):
        self.llm = Llama(
            model_path=LLM_MODEL_PATH,
            n_ctx=LLM_CONTEXT_SIZE,
            n_threads=LLM_THREADS,
            verbose=False
        )

    def generate_answer(self, prompt: str) -> str:
        output = self.llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=GENERATION_MAX_TOKENS,
            temperature=GENERATION_TEMPERATURE,
            top_p=GENERATION_TOP_P,
            repeat_penalty=GENERATION_REPEAT_PENALTY,
            stop=["\n\n\n"]  # дополнительный стоп-токен при необходимости
        )
        answer = output["choices"][0]["message"]["content"]
        return self._postprocess(answer)

    def _postprocess(self, text: str) -> str:
        # Простейшая очистка: удаляем повторения вопроса и артефакты
        lines = text.split("\n")
        clean_lines = []
        for line in lines:
            if line.startswith("Вопрос:") or line.startswith("User:"):
                continue
            clean_lines.append(line)
        return "\n".join(clean_lines).strip()


class ChunkerService:
    """Сервис разбиения статьи на чанки с перекрытием."""
    @staticmethod
    def chunk_text(text: str, max_tokens: int = 400, overlap_ratio: float = 0.2) -> List[str]:
        # Простейшая реализация: разбиение по абзацам с накоплением токенов (приблизительно)
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
        chunks = []
        current_chunk = []
        current_length = 0
        for para in paragraphs:
            # Приблизительная оценка токенов: символы / 1.3
            para_tokens = len(para) / 1.3
            if current_length + para_tokens > max_tokens and current_chunk:
                chunk_text = "\n".join(current_chunk)
                chunks.append(chunk_text)
                # Перекрытие: добавляем последние 20% предыдущего чанка
                overlap_chars = int(len(chunk_text) * overlap_ratio)
                overlap = chunk_text[-overlap_chars:] if overlap_chars > 0 else ""
                current_chunk = [overlap] if overlap else []
                current_length = len(overlap) / 1.3
            current_chunk.append(para)
            current_length += para_tokens
        if current_chunk:
            chunks.append("\n".join(current_chunk))
        return chunks


class RAGPipeline:
    """Основной конвейер: поиск + генерация."""
    def __init__(
        self,
        embedding_service: EmbeddingService,
        index_repo: IndexRepository,
        llm_service: LLMService,
        article_repo: ArticleRepository
    ):
        self.embedding_service = embedding_service
        self.index_repo = index_repo
        self.llm_service = llm_service
        self.article_repo = article_repo

    async def answer_question(self, question: str) -> dict:
        # 1. Получить вектор запроса
        query_vec = self.embedding_service.encode_query(question)

        # 2. Поиск ближайших чанков
        chunks = await self.index_repo.search_similar(query_vec, k=TOP_K_RETRIEVAL)
        if not chunks:
            return {"answer": "Извините, по вашему запросу ничего не найдено в базе знаний.", "sources": []}

        # 3. Формирование промпта
        context_str = ""
        source_articles = set()
        for i, (text, score, article_id) in enumerate(chunks, 1):
            context_str += f"[Источник {i}]: {text}\n"
            source_articles.add(article_id)

        system_msg = (
            "Ты — русскоязычный ассистент ИТ-отдела. Ты говоришь только на русском языке. "
            "Всегда отвечай на русском, даже если вопрос задан на другом языке. "
            "Отвечай строго на основании предоставленного контекста. "
            "Если ответ не может быть получен из контекста, сообщи об этом."
        )
        prompt = f"{system_msg}\n\nКонтекст:\n{context_str}\n\nВопрос: {question}\nОтвет:"

        # 4. Генерация ответа
        answer = self.llm_service.generate_answer(prompt)

        # 5. Получить заголовки статей-источников
        sources = []
        for article_id in source_articles:
            article = await self.article_repo.get_article(article_id)
            if article:
                sources.append({"id": article.id, "title": article.title})
            else:
                sources.append({"id": article_id, "title": "Неизвестная статья"})

        return {"answer": answer, "sources": sources}