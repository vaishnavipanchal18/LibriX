# LibriX System & Event-Streaming Architecture

## 1. End-to-End System Architecture

```mermaid
flowchart LR
    U[Public / Student / Librarian / Admin] --> FE[Frontend: HTML5 + Three.js + ECharts]
    FE -->|REST / WebSocket| API[FastAPI Backend + RBAC]
    API -->|ACID Transactions + Outbox| PG[(PostgreSQL: operations, streaming, analytics, ml)]
    API -->|Outbox Publisher| K[(Apache Kafka KRaft)]
    DS[Official Datasets: Seattle, Princeton, SF, IMLS, India] -->|Chunked Replay| K
    K -->|Consumer Groups| W[Python Stream Consumers]
    W -->|Idempotent Upsert| PG
    W -->|Invalid Schema| DLQ[library.dead-letter.v1]
    PG -->|75:25 Split| ML[Scikit-learn & Statsmodels]
    ML -->|Forecasts & Recs| PG
    API -->|/metrics| PROM[Prometheus & Grafana]
```

## 2. Transactional Outbox & Kafka Lifecycle

```mermaid
sequenceDiagram
    participant L as Librarian
    participant API as FastAPI
    participant DB as PostgreSQL
    participant OP as Outbox Publisher
    participant K as Apache Kafka
    participant C as Stream Consumer

    L->>API: POST /api/loans/issue
    API->>DB: BEGIN TX -> Lock BookCopy -> Insert Loan -> Insert OutboxEvent
    DB-->>API: COMMIT (Loan valid even if Kafka offline)
    OP->>DB: Poll pending OutboxEvent
    OP->>K: Produce BOOK_BORROWED (acks=all)
    K-->>OP: Delivery Ack -> Mark published
    K->>C: Poll batch
    C->>DB: Check (event_id, consumer_group) -> Update analytics -> COMMIT
    C->>K: Synchronous manual offset commit
```

## 3. PostgreSQL Four-Schema Design

- `operations`: `libraries`, `roles`, `users`, `authors`, `categories`, `books`, `book_authors`, `book_categories`, `book_copies`, `loans` (partial unique index preventing double-lending), `reservations`, `fines`, `payments`, `notifications`, `reviews`, `wishlists`, `library_settings`, `audit_logs`.
- `streaming`: `dataset_sources`, `ingestion_jobs`, `replay_jobs`, `outbox_events`, `raw_events`, `processed_events`, `rejected_events`, `processing_checkpoints`.
- `analytics`: `hourly_metrics`, `daily_metrics`, `monthly_metrics`, `book_demand`, `category_metrics`, `branch_metrics`, `patron_usage_metrics`, `institutional_statistics`, `benchmark_runs`, `benchmark_measurements`.
- `ml`: `ml_models`, `ml_training_runs`, `ml_evaluation_metrics`, `predictions`, `recommendations`, `detected_anomalies`.
