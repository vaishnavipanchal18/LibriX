# Academic Project Report — LibriX

**Title:** Large-Scale Library Systems Data Processing and Trend Analysis Using Apache Kafka  
**Product:** LibriX  
**Subjects:** Big Data Technologies (BDT) & DevOps

---

## 1. Abstract & Introduction
LibriX is an end-to-end library operations, real-time Apache Kafka event-streaming, and predictive analytics platform. It bridges traditional relational library management with scalable distributed event processing and reproducible Machine Learning under a strict **75% training / 25% testing** evaluation protocol.

## 2. Official Datasets Used (`datasets/SOURCES.md`)
1. **Seattle Public Library — Checkouts by Title** (`seattle_checkouts_monthly.csv`, 261,539 rows, 2018–2026, Public Domain).
2. **Seattle Public Library — Physical Item Checkouts** (`seattle_physical_checkouts.csv`, 145,645 timestamped rows, Jan 2024, Public Domain).
3. **Princeton University — Shakespeare and Company Project v2.0** (`princeton_books.csv`, `princeton_events.csv`, `princeton_members.csv`, `princeton_book_creators.csv`, 1919–1962, CC BY 4.0).
4. **San Francisco Public Library — Library Usage** (`sf_library_usage.csv`, 450,359 rows, PDDL).
5. **Institute of Museum and Library Services (IMLS) — Public Libraries Survey** (`imls_pls_2019.csv`–`2023.csv`, ~9,250 library systems/year, U.S. Public Domain).
6. **Ministry of Culture, Government of India / RRRLF (PIB PRID 2204106)** (`india_statewise_public_libraries.csv`, 36 States/UTs; `india_nml_funding_assistance.csv`, 64 NML rows).

## 3. Machine Learning Methodology & Verified 75:25 Results
- **Demand Forecasting (`seattle_checkouts_monthly.csv`, 104 months):** Chronological split — `78` training months (`2018-01` to `2024-06`) and `26` held-out test months (`2024-07` to `2026-08`).
  - `MovingAverage3`: MAE = `15,201.10`, RMSE = `19,499.90`, WAPE = `8.56%`, R² = `0.4475`
  - `GradientBoostingRegressor`: MAE = `20,600.51`, RMSE = `25,656.30`, WAPE = `11.60%`, R² = `0.0435`
  - `RandomForestRegressor`: MAE = `25,370.10`, RMSE = `30,461.03`, WAPE = `14.29%`
- **Anomaly Detection (`IsolationForest`):** Fit on earliest 75% (`78` months), evaluated on held-out 25% (`26` months) + synthetic spike injection (`injected_spike_detected = true`).
- **Patron Segmentation (`sf_library_usage.csv`):** `train_test_split(test_size=0.25, random_state=42)` (`45,000` train / `15,000` test), K-Means (`k=4`), held-out Silhouette Score = `0.9110`.
- **Princeton Recommendation Baseline (`princeton_events.csv`):** Chronological 75:25 split (`15,768` train / `5,257` test interactions), `Precision@5 = 0.015`, `Recall@5 = 0.0024`.

## 4. Measured Stream-Processor Benchmarks (Local Hardware)
- `1,000` events: `1.4329s` (`697.88 events/sec`), P50 = `1.376 ms`, P95 = `1.567 ms`, P99 = `2.013 ms`.
- `5,000` events: `7.2720s` (`687.56 events/sec`), P50 = `1.394 ms`, P95 = `1.702 ms`, P99 = `2.258 ms`.

## 5. Verified References
1. Kreps, J., Narkhede, N., & Rao, J. (2011). *Kafka: A Distributed Messaging System for Log Processing*. NetDB Workshop.
2. Kotin, J., et al. *Shakespeare and Company Project Datasets*, Princeton University Center for Digital Humanities (`doi:10.34770/kf6c-b079`).
3. City of Seattle Open Data Portal — *Checkouts by Title* (`tmmm-ytt6`) & *Physical Items* (`5src-czff`).
4. Institute of Museum and Library Services (IMLS) — *Public Libraries Survey (FY2019–FY2023)*.
5. Press Information Bureau, Government of India — *National Mission on Libraries* (`PRID=2204106`, 15 Dec 2025).
