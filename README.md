# LibriX — Intelligent Library Management & Apache Kafka Analytics Platform

**Academic Title:** *Large-Scale Library Systems Data Processing and Trend Analysis Using Apache Kafka*  
**Tagline:** *Transforming Library Data into Intelligent Decisions.*  
**Repository:** `https://github.com/vaishnavipanchal18/LibriX.git`

---

## Problem Statement & Proposed Solution

Traditional library management systems focus almost exclusively on CRUD operations (storing books, registering members, recording loans) and lack continuous analytical processing, real-time demand visibility, and predictive intelligence.

**LibriX** unifies a full ACID PostgreSQL operational library management system with a genuine **Apache Kafka (KRaft)** event-streaming pipeline, chunked official dataset ingestion, and a **75:25 train/test Machine Learning engine**:
- **Operational OLTP (`operations` schema):** Books, physical copies with unique barcodes, row-locked book issue/return, reservation queues, overdue fine calculation, payments, notifications, and audit logs.
- **Transactional Outbox (`streaming` schema):** Operational mutations commit atomically with outbox events so temporary Kafka outages never lose analytical events.
- **Apache Kafka Streaming:** Versioned JSON events across `library.circulation.v1`, `library.reservations.v1`, `library.search.v1`, `library.inventory.v1`, `library.historical.v1`, and `library.dead-letter.v1` with idempotent consumer deduplication.
- **Official Datasets (`datasets/SOURCES.md`):** Genuine data downloaded directly from Seattle Public Library, Princeton University (Shakespeare & Company Project), San Francisco Public Library, U.S. IMLS Public Libraries Survey, and Government of India (Ministry of Culture / RRRLF via PIB).
- **Machine Learning (Mandatory 75:25 Split):** Chronological 75:25 demand forecasting (Moving Average, Seasonal Naive, Holt-Winters, Random Forest, Gradient Boosting), Isolation Forest anomaly detection, TF-IDF cosine recommendations, K-Means patron segmentation, and explainable purchase scoring.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | HTML5, CSS3 (Dark & Light themes), Vanilla JavaScript ES6+, Three.js, GSAP, Apache ECharts |
| **Backend** | Python, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2, Alembic, Argon2, PyJWT, Prometheus |
| **Streaming** | Apache Kafka (KRaft mode), `confluent-kafka`, Transactional Outbox, Replay Engine, DLQ |
| **Database** | PostgreSQL 16 (`operations`, `streaming`, `analytics`, `ml` schemas) |
| **Machine Learning** | Scikit-learn, Statsmodels, Pandas, NumPy, Joblib, Matplotlib |
| **DevOps & Cloud** | Docker, Docker Compose, Nginx, Prometheus, Grafana, GitHub Actions, Vercel, Render, Neon, Aiven |

---

## Quick Start (Local Docker Compose)

```bash
# 1. Copy environment template
cp .env.example .env

# 2. Build and start PostgreSQL, Kafka (KRaft), FastAPI, Stream Worker, and Nginx Frontend
docker compose up -d --build

# 3. Verify running containers
docker compose ps

# 4. Run database migrations
docker compose exec backend alembic upgrade head

# 5. (Optional) Start Prometheus & Grafana monitoring
docker compose --profile monitoring up -d
```

- **Website:** `http://localhost:8080`
- **Swagger API Docs:** `http://localhost:8000/docs`
- **Prometheus:** `http://localhost:9090`
- **Grafana:** `http://localhost:3000`

---

## Local Python Development & ML Training

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

# Run full test suite & linter
ruff check backend streaming data_engineering machine_learning tests
pytest backend/tests tests -v

# Train and evaluate all ML models using mandatory 75:25 split
python -m machine_learning.train --test-size 0.25

# Run reproducible stream-processor benchmark
python -m scripts.benchmark.kafka_benchmark --events 5000
```

---

## Documentation Index

- [Project Specification](docs/PROJECT_SPEC.md)
- [System & Kafka Architecture](docs/ARCHITECTURE.md)
- [Official Dataset Sources & Checksums](datasets/SOURCES.md)
- [Deployment Guide (Docker & Free Cloud)](docs/DEPLOYMENT.md)
- [Hackathon Demo Script & Judge Q&A](docs/HACKATHON_DEMO.md)
- [Academic Project Report](docs/ACADEMIC_REPORT.md)
- [Implementation Status](IMPLEMENTATION_STATUS.md)

## License

MIT License — see [LICENSE](LICENSE).
