"""Locust HTTP load test for LibriX FastAPI endpoints."""

from locust import HttpUser, between, task


class LibriXUser(HttpUser):
    wait_time = between(0.5, 2.0)

    @task(3)
    def browse_books(self):
        self.client.get("/api/books?page=1&page_size=12")

    @task(2)
    def analytics_overview(self):
        self.client.get("/api/analytics/overview")

    @task(1)
    def health_live(self):
        self.client.get("/health/live")
