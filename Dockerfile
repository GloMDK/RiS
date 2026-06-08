FROM python:3.11-slim

WORKDIR /app

# Установка системных зависимостей (для llama-cpp-python может потребоваться gcc/g++ и libopenblas-dev, но slim версия python уже содержит необходимое)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ./app ./app

# Модели будут монтироваться как том, поэтому не копируем их в образ
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]