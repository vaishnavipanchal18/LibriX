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
COPY machine_learning /app/machine_learning
COPY database /app/database
COPY scripts /app/scripts

RUN addgroup --system librix && adduser --system --ingroup librix librix && \
    mkdir -p /app/datasets/raw /app/datasets/processed /app/machine_learning/trained_models && \
    chown -R librix:librix /app

USER librix

EXPOSE 8000

CMD ["sh", "-c", "cd /app/backend && alembic upgrade head && cd /app && uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
