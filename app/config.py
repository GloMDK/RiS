import os

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_DB = 0

INDEX_NAME = "idx:chunks"
VECTOR_DIM = 384  # размерность модели paraphrase-multilingual-MiniLM-L12-v2
HNSW_M = 16
EF_CONSTRUCTION = 200
EF_RUNTIME = 100

# Путь к модели GGUF внутри контейнера (монтируется через volume)
LLM_MODEL_PATH = os.getenv("LLM_MODEL_PATH", "/models/model.gguf")
LLM_CONTEXT_SIZE = 4096
LLM_THREADS = 8

# Параметры генерации
GENERATION_MAX_TOKENS = 512
GENERATION_TEMPERATURE = 0.3
GENERATION_TOP_P = 0.9
GENERATION_REPEAT_PENALTY = 1.1

# Порог близости для отсеивания нерелевантных запросов
SIMILARITY_THRESHOLD = 0.35
TOP_K_RETRIEVAL = 5  # число чанков, подаваемых в LLM

FRONTEND_PATH = os.getenv("FRONTEND_PATH", "/frontend")