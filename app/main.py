import asyncio
import os
from contextlib import asynccontextmanager
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

import redis.asyncio as redis

from .config import REDIS_HOST, REDIS_PORT, REDIS_DB
from .models import Article
from .repositories import ArticleRepository, IndexRepository
from .services import EmbeddingService, LLMService, ChunkerService, RAGPipeline
from .models import Chunk
import uuid

# Глобальные объекты сервисов (инициализируются при старте)
article_repo: ArticleRepository = None
index_repo: IndexRepository = None
rag_pipeline: RAGPipeline = None
embedding_service: EmbeddingService = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global article_repo, index_repo, rag_pipeline, embedding_service

    # Подключение к Redis
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)
    article_repo = ArticleRepository(r)
    index_repo = IndexRepository(r)

    # Создание индекса (если не существует)
    await index_repo.create_index_if_not_exists()

    # Инициализация сервисов
    embedding_service = EmbeddingService()
    llm_service = LLMService()
    rag_pipeline = RAGPipeline(embedding_service, index_repo, llm_service, article_repo)

    print("Application started successfully.")
    yield
    await r.close()

app = FastAPI(title="Knowledge Management System", lifespan=lifespan)

# Разрешаем CORS для фронтенда (в production можно сузить)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_dir = os.environ.get("FRONTEND_PATH", "/frontend")
# Раздача статических файлов (CSS, JS) по пути /static
if os.path.isdir(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

# Главная страница
@app.get("/")
async def read_index():
    index_path = os.path.join(frontend_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Frontend not found"}


@app.get("/api/articles")
async def list_articles(offset: int = 0, limit: int = 50):
    articles = await article_repo.list_articles(offset, limit)
    return [{"id": a.id, "title": a.title, "tags": a.tags, "updated_at": a.updated_at} for a in articles]

@app.get("/api/articles/{article_id}")
async def get_article(article_id: str):
    article = await article_repo.get_article(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article

@app.post("/api/articles")
async def create_article(article: Article):
    article_id = await article_repo.save_article(article)
    # Чанкование и индексация
    chunks = ChunkerService.chunk_text(article.content)
    for i, chunk_text in enumerate(chunks):
        chunk = Chunk(
            id=uuid.uuid4().hex,
            article_id=article_id,
            chunk_index=i,
            text=chunk_text,
            embedding=embedding_service.encode_query(chunk_text)  # encode_query нормализует
        )
        await index_repo.add_chunk(chunk)
    return {"id": article_id, "message": "Article created"}

@app.put("/api/articles/{article_id}")
async def update_article(article_id: str, article: Article):
    exists = await article_repo.get_article(article_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Article not found")
    # Удаляем старые чанки
    await index_repo.delete_chunks_by_article(article_id)
    # Обновляем статью
    article.id = article_id
    await article_repo.save_article(article)
    # Переиндексация
    chunks = ChunkerService.chunk_text(article.content)
    for i, chunk_text in enumerate(chunks):
        chunk = Chunk(
            id=uuid.uuid4().hex,
            article_id=article_id,
            chunk_index=i,
            text=chunk_text,
            embedding=embedding_service.encode_query(chunk_text)
        )
        await index_repo.add_chunk(chunk)
    return {"id": article_id, "message": "Article updated"}

@app.delete("/api/articles/{article_id}")
async def delete_article(article_id: str):
    exists = await article_repo.get_article(article_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Article not found")
    await article_repo.delete_article(article_id)
    await index_repo.delete_chunks_by_article(article_id)
    return {"message": "Article deleted"}


class ChatRequest(BaseModel):
    question: str

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    result = await rag_pipeline.answer_question(request.question)
    return result