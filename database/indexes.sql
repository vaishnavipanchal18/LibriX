-- =============================================================================
-- LibriX Performance Indexes
-- =============================================================================

CREATE INDEX IF NOT EXISTS idx_books_title ON operations.books USING gin (to_tsvector('english', title));
CREATE INDEX IF NOT EXISTS idx_books_isbn ON operations.books (isbn);
CREATE INDEX IF NOT EXISTS idx_book_copies_book_status ON operations.book_copies (book_id, status);
CREATE INDEX IF NOT EXISTS idx_loans_user_status ON operations.loans (user_id, status);
CREATE INDEX IF NOT EXISTS idx_loans_due_date ON operations.loans (due_date) WHERE status IN ('active', 'overdue');
CREATE INDEX IF NOT EXISTS idx_reservations_book_status ON operations.reservations (book_id, status, queue_position);
CREATE INDEX IF NOT EXISTS idx_fines_user_status ON operations.fines (user_id, status);
CREATE INDEX IF NOT EXISTS idx_notifications_user_unread ON operations.notifications (user_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON operations.audit_logs (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_outbox_pending ON streaming.outbox_events (publish_status, created_at) WHERE publish_status = 'pending';
CREATE INDEX IF NOT EXISTS idx_raw_events_time ON streaming.raw_events (event_time DESC);
CREATE INDEX IF NOT EXISTS idx_raw_events_mode_type ON streaming.raw_events (source_mode, event_type);
CREATE INDEX IF NOT EXISTS idx_rejected_events_created ON streaming.rejected_events (created_at DESC);

CREATE INDEX IF NOT EXISTS idx_daily_metrics_date ON analytics.daily_metrics (metric_date DESC, source_mode);
CREATE INDEX IF NOT EXISTS idx_monthly_metrics_ym ON analytics.monthly_metrics (year_month DESC, source_mode);
CREATE INDEX IF NOT EXISTS idx_book_demand_top ON analytics.book_demand (source_mode, total_checkouts DESC);
CREATE INDEX IF NOT EXISTS idx_inst_stats_country_year ON analytics.institutional_statistics (country, reporting_year);

CREATE INDEX IF NOT EXISTS idx_predictions_model_kind ON ml.predictions (model_id, prediction_kind, forecast_date);
CREATE INDEX IF NOT EXISTS idx_anomalies_period ON ml.detected_anomalies (period, split_name);
