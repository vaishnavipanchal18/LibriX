"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for LibriX backend and embedded/standalone workers."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LibriX"
    app_env: str = "development"
    deployment_mode: Literal["local", "cloud", "test"] = "local"
    log_level: str = "INFO"

    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost,http://127.0.0.1,http://localhost:8000,http://127.0.0.1:8000,http://localhost:8080,http://127.0.0.1:8080,http://localhost:3000"

    # Database
    database_url: str = "postgresql+psycopg://librix:librix_local_dev@localhost:5432/librix"
    db_pool_size: int = 10
    db_max_overflow: int = 10

    # Security & Auth
    jwt_secret: str = Field(
        default="librix-dev-only-change-in-production-at-least-32-chars",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_security_protocol: str = "PLAINTEXT"
    kafka_sasl_mechanism: str = ""
    kafka_sasl_username: str = ""
    kafka_sasl_password: str = ""
    kafka_ssl_ca_path: str = ""
    kafka_ssl_cert_path: str = ""
    kafka_ssl_key_path: str = ""
    kafka_consumer_group: str = "librix-analytics"
    kafka_topic_prefix: str = "library"
    kafka_default_partitions: int = 3

    # Feature flags
    enable_embedded_worker: bool = False
    enable_heavy_benchmarks: bool = True
    enable_ml_training: bool = True

    # Paths
    dataset_directory: str = "./datasets/raw"
    processed_dataset_directory: str = "./datasets/processed"
    ml_model_directory: str = "./machine_learning/trained_models"

    # Seed defaults
    admin_email: str = "admin@librix.local"
    admin_password: str = "ChangeMe!LibriX2026"
    admin_full_name: str = "LibriX System Administrator"
    seed_demo_users: bool = True
    librarian_email: str = "librarian@librix.local"
    librarian_password: str = "ChangeMe!LibriXLib2026"
    student_email: str = "student@librix.local"
    student_password: str = "ChangeMe!LibriXStu2026"

    # Operational policy defaults
    default_borrow_days: int = 14
    max_active_loans: int = 3
    fine_per_overdue_day: float = 5.0
    max_overdue_fine: float = 500.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def dataset_dir_path(self) -> Path:
        return Path(self.dataset_directory).resolve()

    @property
    def processed_dir_path(self) -> Path:
        return Path(self.processed_dataset_directory).resolve()

    @property
    def ml_model_dir_path(self) -> Path:
        return Path(self.ml_model_directory).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
