FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    librdkafka-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY streaming /app/streaming
COPY data_engineering /app/data_engineering
COPY database /app/database

RUN addgroup --system librix && adduser --system --ingroup librix librix && \
    mkdir -p /app/datasets/raw /app/datasets/processed && \
    chown -R librix:librix /app

USER librix

CMD ["python", "-m", "streaming.worker_runner"]
