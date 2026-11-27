# LibriX — 6-Minute Hackathon Demo Script & Judge Q&A

## 6-Minute Live Demonstration Script

1. **0:00–1:00 | Problem & 3D Landing (`index.html`):** Introduce LibriX ("Transforming Library Data into Intelligent Decisions"). Highlight the Three.js 3D open-book particle universe, Light/Dark theme switcher, and live PostgreSQL/Kafka KPIs.
2. **1:00–2:00 | Real Operational Circulation (`librarian/dashboard.html`):** Issue a physical book copy by barcode. Explain that FastAPI locks the physical copy (`SELECT ... FOR UPDATE`), creates the loan, and writes a `BOOK_BORROWED` event into `streaming.outbox_events` in the same ACID transaction.
3. **2:00–3:15 | Interactive 3D Kafka Pipeline (`architecture.html` & `admin/dashboard.html`):** Click the 3D nodes (Outbox -> Kafka KRaft Partitions -> Stream Consumer -> Analytics). Open Admin Command Center -> Live Event Stream to show real processed events, idempotent deduplication, and dead-letter routing.
4. **3:15–4:30 | Official Datasets & India Library Map (`data-explorer.html`):** Show the 6 genuine official sources (`datasets/SOURCES.md`): Seattle Public Library, Princeton Shakespeare & Company (1919–1962), San Francisco Public Library, US IMLS, and Government of India RRRLF state-wise data.
5. **4:30–5:30 | Machine Learning 75:25 Split (`admin/dashboard.html` -> AI Predictions):** Show the chronological 75% train (`2018-01` to `2024-06`) vs 25% unseen test (`2024-07` to `2026-08`) evaluation, MAE/RMSE/WAPE metrics, 6-month forecast, and TF-IDF recommendations.
6. **5:30–6:00 | DevOps & Benchmarks:** Summarize Docker Compose, GitHub Actions CI/CD, Prometheus/Grafana, and reproducible local stream-processor benchmarks.

---

## Technical Judge Q&A

- **Q: Why use both PostgreSQL and Apache Kafka instead of only one?**  
  PostgreSQL guarantees ACID consistency and row-level locking for operational lending (two students can never borrow the same physical copy). Kafka decouples asynchronous analytical aggregation, historical dataset replay, and multi-consumer stream processing.
- **Q: What happens if Kafka goes down during a live book checkout?**  
  The Transactional Outbox (`streaming.outbox_events`) commits the event in the same SQL transaction as the loan. The loan succeeds immediately, and the Outbox Publisher retries publishing to Kafka once the broker recovers.
- **Q: How do you prevent double-counting on Kafka retries?**  
  Every event carries a unique `event_id` (deterministic SHA-256 for historical replay, UUIDv4 for live). Consumers record `(event_id, consumer_group)` in `streaming.processed_events` inside the same DB transaction as analytical increments.
- **Q: How do you prevent data leakage in time-series ML?**  
  We sort Seattle monthly checkouts chronologically, take the earliest 75% (`78` months) for training and the latest 25% (`26` months) for unseen testing with zero shuffling, and compute lag features strictly from past observations.
