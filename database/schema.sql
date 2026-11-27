-- =============================================================================
-- LibriX Complete PostgreSQL Schema
-- Schemas: operations, streaming, analytics, ml
-- Authoritative evolution is managed via Alembic (backend/migrations).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS operations;
CREATE SCHEMA IF NOT EXISTS streaming;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS ml;

-- -----------------------------------------------------------------------------
-- 1. OPERATIONS SCHEMA
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS operations.libraries (
    id SERIAL PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    city VARCHAR(120),
    state VARCHAR(120),
    country VARCHAR(120) DEFAULT 'India',
    address TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.roles (
    id SERIAL PRIMARY KEY,
    name VARCHAR(32) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS operations.users (
    id SERIAL PRIMARY KEY,
    library_id INTEGER REFERENCES operations.libraries(id) ON DELETE SET NULL,
    role_id INTEGER NOT NULL REFERENCES operations.roles(id),
    member_code VARCHAR(40) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(200) NOT NULL,
    password_hash TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('pending', 'active', 'suspended', 'archived')),
    phone VARCHAR(32),
    department VARCHAR(120),
    is_demo_restricted BOOLEAN NOT NULL DEFAULT FALSE,
    refresh_token_hash TEXT,
    reset_token_hash TEXT,
    reset_token_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.authors (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    biography TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL UNIQUE,
    slug VARCHAR(150) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS operations.books (
    id SERIAL PRIMARY KEY,
    isbn VARCHAR(32) UNIQUE,
    title VARCHAR(500) NOT NULL,
    subtitle VARCHAR(500),
    publisher VARCHAR(255),
    publication_year INTEGER,
    edition VARCHAR(64),
    language VARCHAR(64) DEFAULT 'English',
    material_type VARCHAR(64) NOT NULL DEFAULT 'BOOK',
    description TEXT,
    cover_image_url TEXT,
    subjects TEXT,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.book_authors (
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES operations.authors(id) ON DELETE CASCADE,
    PRIMARY KEY (book_id, author_id)
);

CREATE TABLE IF NOT EXISTS operations.book_categories (
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES operations.categories(id) ON DELETE CASCADE,
    PRIMARY KEY (book_id, category_id)
);

CREATE TABLE IF NOT EXISTS operations.book_copies (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    library_id INTEGER NOT NULL REFERENCES operations.libraries(id) ON DELETE CASCADE,
    accession_number VARCHAR(64) NOT NULL UNIQUE,
    barcode VARCHAR(64) NOT NULL UNIQUE,
    shelf_number VARCHAR(32),
    rack_number VARCHAR(32),
    condition VARCHAR(32) NOT NULL DEFAULT 'good' CHECK (condition IN ('new', 'good', 'fair', 'damaged')),
    status VARCHAR(32) NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'issued', 'reserved', 'lost', 'damaged', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.loans (
    id SERIAL PRIMARY KEY,
    copy_id INTEGER NOT NULL REFERENCES operations.book_copies(id),
    user_id INTEGER NOT NULL REFERENCES operations.users(id),
    issued_by INTEGER REFERENCES operations.users(id),
    issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    due_date TIMESTAMPTZ NOT NULL,
    returned_at TIMESTAMPTZ,
    renew_count INTEGER NOT NULL DEFAULT 0 CHECK (renew_count >= 0),
    status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'returned', 'overdue', 'lost')),
    notes TEXT
);

-- Enforce that a single physical book copy cannot have more than one active/overdue loan
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_loan_per_copy
    ON operations.loans(copy_id)
    WHERE status IN ('active', 'overdue');

CREATE TABLE IF NOT EXISTS operations.reservations (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES operations.users(id) ON DELETE CASCADE,
    library_id INTEGER REFERENCES operations.libraries(id),
    queue_position INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'ready_for_pickup', 'fulfilled', 'expired', 'cancelled')),
    requested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    fulfilled_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS operations.fines (
    id SERIAL PRIMARY KEY,
    loan_id INTEGER NOT NULL REFERENCES operations.loans(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES operations.users(id) ON DELETE CASCADE,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 0),
    paid_amount NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
    status VARCHAR(32) NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid', 'partial', 'paid', 'waived')),
    reason VARCHAR(255) NOT NULL DEFAULT 'Overdue return fine',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS operations.payments (
    id SERIAL PRIMARY KEY,
    fine_id INTEGER NOT NULL REFERENCES operations.fines(id) ON DELETE CASCADE,
    recorded_by INTEGER REFERENCES operations.users(id),
    amount NUMERIC(10, 2) NOT NULL CHECK (amount > 0),
    method VARCHAR(32) NOT NULL DEFAULT 'cash',
    receipt_number VARCHAR(64) NOT NULL UNIQUE,
    paid_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.notifications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES operations.users(id) ON DELETE CASCADE,
    category VARCHAR(64) NOT NULL,
    title VARCHAR(200) NOT NULL,
    message TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.reviews (
    id SERIAL PRIMARY KEY,
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES operations.users(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (book_id, user_id)
);

CREATE TABLE IF NOT EXISTS operations.wishlists (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES operations.users(id) ON DELETE CASCADE,
    book_id INTEGER NOT NULL REFERENCES operations.books(id) ON DELETE CASCADE,
    added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, book_id)
);

CREATE TABLE IF NOT EXISTS operations.library_settings (
    key VARCHAR(100) PRIMARY KEY,
    value VARCHAR(500) NOT NULL,
    description TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS operations.audit_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES operations.users(id) ON DELETE SET NULL,
    action VARCHAR(120) NOT NULL,
    entity_type VARCHAR(80),
    entity_id VARCHAR(80),
    details JSONB,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 2. STREAMING SCHEMA
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS streaming.dataset_sources (
    id SERIAL PRIMARY KEY,
    dataset_key VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    publisher VARCHAR(255) NOT NULL,
    source_url TEXT NOT NULL,
    license VARCHAR(200) NOT NULL,
    reporting_period VARCHAR(120),
    filename VARCHAR(255) NOT NULL,
    file_size_bytes BIGINT,
    sha256_checksum VARCHAR(64),
    verified_row_count BIGINT,
    schema_summary JSONB,
    data_quality_summary JSONB,
    limitations TEXT,
    last_inspected_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS streaming.ingestion_jobs (
    id SERIAL PRIMARY KEY,
    dataset_source_id INTEGER NOT NULL REFERENCES streaming.dataset_sources(id) ON DELETE CASCADE,
    mode VARCHAR(32) NOT NULL DEFAULT 'HISTORICAL' CHECK (mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'paused', 'completed', 'cancelled', 'failed')),
    chunk_size INTEGER NOT NULL DEFAULT 5000,
    row_limit INTEGER,
    total_rows BIGINT DEFAULT 0,
    processed_rows BIGINT NOT NULL DEFAULT 0,
    rejected_rows BIGINT NOT NULL DEFAULT 0,
    last_processed_offset BIGINT NOT NULL DEFAULT 0,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_by INTEGER REFERENCES operations.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS streaming.replay_jobs (
    id SERIAL PRIMARY KEY,
    dataset_source_id INTEGER NOT NULL REFERENCES streaming.dataset_sources(id) ON DELETE CASCADE,
    topic VARCHAR(120) NOT NULL DEFAULT 'library.historical.v1',
    mode VARCHAR(32) NOT NULL DEFAULT 'HISTORICAL' CHECK (mode IN ('HISTORICAL', 'SIMULATION')),
    status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'paused', 'completed', 'stopped', 'failed')),
    target_rate_per_sec INTEGER NOT NULL DEFAULT 500,
    row_limit INTEGER,
    date_from VARCHAR(32),
    date_to VARCHAR(32),
    events_published BIGINT NOT NULL DEFAULT 0,
    events_failed BIGINT NOT NULL DEFAULT 0,
    last_row_index BIGINT NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_by INTEGER REFERENCES operations.users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS streaming.outbox_events (
    id BIGSERIAL PRIMARY KEY,
    event_id VARCHAR(128) NOT NULL UNIQUE,
    topic VARCHAR(120) NOT NULL,
    partition_key VARCHAR(128) NOT NULL,
    event_type VARCHAR(80) NOT NULL,
    payload JSONB NOT NULL,
    publish_status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (publish_status IN ('pending', 'published', 'failed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS streaming.raw_events (
    id BIGSERIAL PRIMARY KEY,
    event_id VARCHAR(128) NOT NULL UNIQUE,
    schema_version INTEGER NOT NULL DEFAULT 1,
    event_type VARCHAR(80) NOT NULL,
    event_time TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100),
    library_id VARCHAR(64),
    book_id VARCHAR(128),
    member_id VARCHAR(128),
    category VARCHAR(255),
    quantity INTEGER NOT NULL DEFAULT 1,
    kafka_topic VARCHAR(120),
    kafka_partition INTEGER,
    kafka_offset BIGINT,
    payload JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS streaming.processed_events (
    event_id VARCHAR(128) NOT NULL,
    consumer_group VARCHAR(120) NOT NULL,
    topic VARCHAR(120) NOT NULL,
    kafka_partition INTEGER,
    kafka_offset BIGINT,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (event_id, consumer_group)
);

CREATE TABLE IF NOT EXISTS streaming.rejected_events (
    id BIGSERIAL PRIMARY KEY,
    event_id VARCHAR(128),
    source_mode VARCHAR(32),
    dataset_id VARCHAR(100),
    reason TEXT NOT NULL,
    raw_payload JSONB,
    routed_to_dlq BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS streaming.processing_checkpoints (
    checkpoint_key VARCHAR(150) PRIMARY KEY,
    consumer_group VARCHAR(120) NOT NULL,
    topic VARCHAR(120) NOT NULL,
    kafka_partition INTEGER NOT NULL,
    last_offset BIGINT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- 3. ANALYTICS SCHEMA
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS analytics.hourly_metrics (
    metric_hour TIMESTAMPTZ NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL DEFAULT 'live',
    library_id VARCHAR(64) NOT NULL DEFAULT 'LIB-001',
    event_type VARCHAR(80) NOT NULL,
    event_count BIGINT NOT NULL DEFAULT 0,
    total_quantity BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (metric_hour, source_mode, dataset_id, library_id, event_type)
);

CREATE TABLE IF NOT EXISTS analytics.daily_metrics (
    metric_date DATE NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL DEFAULT 'live',
    library_id VARCHAR(64) NOT NULL DEFAULT 'LIB-001',
    event_type VARCHAR(80) NOT NULL,
    event_count BIGINT NOT NULL DEFAULT 0,
    total_quantity BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (metric_date, source_mode, dataset_id, library_id, event_type)
);

CREATE TABLE IF NOT EXISTS analytics.monthly_metrics (
    year_month VARCHAR(7) NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL DEFAULT 'live',
    material_type VARCHAR(64) NOT NULL DEFAULT 'ALL',
    event_count BIGINT NOT NULL DEFAULT 0,
    total_quantity BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (year_month, source_mode, dataset_id, material_type)
);

CREATE TABLE IF NOT EXISTS analytics.book_demand (
    book_key VARCHAR(255) NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL DEFAULT 'live',
    title VARCHAR(500) NOT NULL,
    author VARCHAR(255),
    category VARCHAR(255),
    material_type VARCHAR(64),
    total_checkouts BIGINT NOT NULL DEFAULT 0,
    event_count BIGINT NOT NULL DEFAULT 0,
    last_activity_at TIMESTAMPTZ,
    PRIMARY KEY (book_key, source_mode, dataset_id)
);

CREATE TABLE IF NOT EXISTS analytics.category_metrics (
    category VARCHAR(255) NOT NULL,
    year_month VARCHAR(7) NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL DEFAULT 'live',
    total_quantity BIGINT NOT NULL DEFAULT 0,
    event_count BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (category, year_month, source_mode, dataset_id)
);

CREATE TABLE IF NOT EXISTS analytics.branch_metrics (
    branch_name VARCHAR(200) NOT NULL,
    source_mode VARCHAR(32) NOT NULL CHECK (source_mode IN ('HISTORICAL', 'LIVE', 'SIMULATION')),
    dataset_id VARCHAR(100) NOT NULL,
    patron_count BIGINT NOT NULL DEFAULT 0,
    total_checkouts BIGINT NOT NULL DEFAULT 0,
    total_renewals BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (branch_name, source_mode, dataset_id)
);

CREATE TABLE IF NOT EXISTS analytics.patron_usage_metrics (
    patron_type VARCHAR(150) NOT NULL,
    age_range VARCHAR(80) NOT NULL DEFAULT 'Unknown',
    dataset_id VARCHAR(100) NOT NULL,
    patron_count BIGINT NOT NULL DEFAULT 0,
    total_checkouts BIGINT NOT NULL DEFAULT 0,
    total_renewals BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (patron_type, age_range, dataset_id)
);

CREATE TABLE IF NOT EXISTS analytics.institutional_statistics (
    id SERIAL PRIMARY KEY,
    dataset_id VARCHAR(100) NOT NULL,
    country VARCHAR(64) NOT NULL,
    region_or_state VARCHAR(150) NOT NULL,
    reporting_year VARCHAR(32) NOT NULL,
    institution_name VARCHAR(255),
    library_count INTEGER,
    visits BIGINT,
    circulation BIGINT,
    collection_size BIGINT,
    metrics_json JSONB
);

CREATE TABLE IF NOT EXISTS analytics.benchmark_runs (
    id SERIAL PRIMARY KEY,
    run_name VARCHAR(150) NOT NULL,
    workload_type VARCHAR(64) NOT NULL,
    source_mode VARCHAR(32) NOT NULL DEFAULT 'SIMULATION',
    target_events BIGINT NOT NULL,
    target_rate_per_sec INTEGER NOT NULL,
    partitions INTEGER NOT NULL DEFAULT 3,
    consumer_count INTEGER NOT NULL DEFAULT 1,
    batch_size INTEGER NOT NULL DEFAULT 500,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    published_events BIGINT NOT NULL DEFAULT 0,
    processed_events BIGINT NOT NULL DEFAULT 0,
    published_eps DOUBLE PRECISION,
    processed_eps DOUBLE PRECISION,
    p50_latency_ms DOUBLE PRECISION,
    p95_latency_ms DOUBLE PRECISION,
    p99_latency_ms DOUBLE PRECISION,
    error_count BIGINT NOT NULL DEFAULT 0,
    duplicate_count BIGINT NOT NULL DEFAULT 0,
    duration_seconds DOUBLE PRECISION,
    hardware_info JSONB,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics.benchmark_measurements (
    id BIGSERIAL PRIMARY KEY,
    benchmark_run_id INTEGER NOT NULL REFERENCES analytics.benchmark_runs(id) ON DELETE CASCADE,
    measured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    elapsed_seconds DOUBLE PRECISION NOT NULL,
    published_count BIGINT NOT NULL,
    processed_count BIGINT NOT NULL,
    consumer_lag BIGINT NOT NULL DEFAULT 0,
    throughput_eps DOUBLE PRECISION NOT NULL,
    p95_latency_ms DOUBLE PRECISION
);

-- -----------------------------------------------------------------------------
-- 4. ML SCHEMA
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ml.ml_models (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(150) NOT NULL,
    task_type VARCHAR(80) NOT NULL,
    algorithm VARCHAR(120) NOT NULL,
    version VARCHAR(64) NOT NULL,
    dataset_source VARCHAR(150) NOT NULL,
    split_strategy VARCHAR(120) NOT NULL,
    train_ratio DOUBLE PRECISION NOT NULL DEFAULT 0.75,
    test_ratio DOUBLE PRECISION NOT NULL DEFAULT 0.25,
    random_seed INTEGER,
    artifact_path TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, version)
);

CREATE TABLE IF NOT EXISTS ml.ml_training_runs (
    id SERIAL PRIMARY KEY,
    model_id INTEGER NOT NULL REFERENCES ml.ml_models(id) ON DELETE CASCADE,
    train_record_count INTEGER NOT NULL,
    test_record_count INTEGER NOT NULL,
    train_period VARCHAR(120),
    test_period VARCHAR(120),
    hyperparameters JSONB,
    features_used JSONB,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    trained_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ml.ml_evaluation_metrics (
    id SERIAL PRIMARY KEY,
    training_run_id INTEGER NOT NULL REFERENCES ml.ml_training_runs(id) ON DELETE CASCADE,
    metric_name VARCHAR(64) NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    split_name VARCHAR(32) NOT NULL DEFAULT 'test_25'
);

CREATE TABLE IF NOT EXISTS ml.predictions (
    id BIGSERIAL PRIMARY KEY,
    model_id INTEGER NOT NULL REFERENCES ml.ml_models(id) ON DELETE CASCADE,
    series_key VARCHAR(150) NOT NULL,
    forecast_date VARCHAR(32) NOT NULL,
    actual_value DOUBLE PRECISION,
    predicted_value DOUBLE PRECISION NOT NULL,
    lower_bound DOUBLE PRECISION,
    upper_bound DOUBLE PRECISION,
    prediction_kind VARCHAR(32) NOT NULL CHECK (prediction_kind IN ('test_eval', 'future_forecast')),
    horizon_months INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ml.recommendations (
    id BIGSERIAL PRIMARY KEY,
    rec_type VARCHAR(64) NOT NULL CHECK (rec_type IN ('similar_book', 'purchase_order', 'popular_fallback')),
    book_id INTEGER REFERENCES operations.books(id) ON DELETE CASCADE,
    target_book_id INTEGER REFERENCES operations.books(id) ON DELETE CASCADE,
    score DOUBLE PRECISION NOT NULL,
    reason TEXT NOT NULL,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ml.detected_anomalies (
    id BIGSERIAL PRIMARY KEY,
    model_id INTEGER REFERENCES ml.ml_models(id) ON DELETE SET NULL,
    series_key VARCHAR(150) NOT NULL,
    period VARCHAR(32) NOT NULL,
    observed_value DOUBLE PRECISION NOT NULL,
    expected_value DOUBLE PRECISION,
    anomaly_score DOUBLE PRECISION NOT NULL,
    split_name VARCHAR(32) NOT NULL DEFAULT 'test_25',
    is_injected_test BOOLEAN NOT NULL DEFAULT FALSE,
    explanation TEXT,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
