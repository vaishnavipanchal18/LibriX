# LibriX Deployment Guide (Local Docker & Free Cloud)

## Mode A: Complete Local Docker Deployment (Recommended for Hackathon Demo)

1. Install Docker Desktop on macOS/Windows/Linux.
2. Start all core services (PostgreSQL 16, Apache Kafka KRaft, FastAPI Backend, Stream Worker, Nginx Frontend):
   ```bash
   cp .env.example .env
   docker compose up -d --build
   docker compose exec backend alembic upgrade head
   ```
3. Optional Monitoring Stack (Prometheus + Grafana):
   ```bash
   docker compose --profile monitoring up -d
   ```
4. Useful Kafka CLI checks inside Docker:
   ```bash
   docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:29092 --list
   docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:29092 --describe --group librix-analytics
   ```

---

## Mode B: Strictly Free Cloud Deployment

| Component | Platform | Free Plan Configuration |
|---|---|---|
| Frontend | **Vercel** | Root directory `frontend/`, `cleanUrls: true` via `frontend/vercel.json` |
| Backend API + Embedded Worker | **Render** | `render.yaml` (`plan: free`, `ENABLE_EMBEDDED_WORKER=true`, `--workers 1`, `/health/live`) |
| PostgreSQL | **Neon** | Free tier Postgres; run `alembic upgrade head` against Neon `DATABASE_URL` |
| Apache Kafka | **Aiven** | Free tier Kafka; set `KAFKA_SECURITY_PROTOCOL=SSL` and mount CA/cert/key paths |

### Important Free-Tier Limitations
- Render free web services spin down after 15 minutes of inactivity and experience cold-start delays.
- Do NOT run million-event benchmarks or heavy ML training on Render free compute; train models locally (`python -m machine_learning.train --test-size 0.25`) and serve compact evaluated outputs.

---

## Docker Hub Image Publishing

```bash
docker compose build
docker login
docker tag librix-backend:1.0 YOUR_USERNAME/librix-backend:1.0
docker tag librix-worker:1.0 YOUR_USERNAME/librix-worker:1.0
docker tag librix-frontend:1.0 YOUR_USERNAME/librix-frontend:1.0
docker push YOUR_USERNAME/librix-backend:1.0
docker push YOUR_USERNAME/librix-worker:1.0
docker push YOUR_USERNAME/librix-frontend:1.0
```
