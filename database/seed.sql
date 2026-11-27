-- =============================================================================
-- LibriX Reference SQL Seed (Roles, Default Library, Policies)
-- Note: User accounts with Argon2 hashes are seeded via backend/app/services/seed_service.py
-- =============================================================================

INSERT INTO operations.roles (name, description) VALUES
    ('Admin', 'Full system administration, dataset ingestion, Kafka monitoring, ML & benchmarks'),
    ('Librarian', 'Operational catalog, physical copies, member approvals, loans, returns, fines'),
    ('Student', 'Catalog browsing, reservations, personal loans, wishlist, reviews, notifications')
ON CONFLICT (name) DO NOTHING;

INSERT INTO operations.libraries (code, name, city, state, country, address) VALUES
    ('LIB-001', 'LibriX Central Knowledge Hub', 'Bengaluru', 'Karnataka', 'India', 'Sector 4, Knowledge Corridor')
ON CONFLICT (code) DO NOTHING;

INSERT INTO operations.library_settings (key, value, description) VALUES
    ('borrow_duration_days', '14', 'Default borrowing duration in days'),
    ('max_active_loans', '3', 'Maximum concurrent active loans per student/member'),
    ('fine_per_overdue_day', '5.00', 'Overdue fine per day in INR'),
    ('max_overdue_fine', '500.00', 'Maximum fine cap per overdue loan in INR'),
    ('reservation_hold_days', '3', 'Days a ready reservation is held before expiration')
ON CONFLICT (key) DO NOTHING;
