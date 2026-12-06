-- 005: least-privilege grants (CONTRACTS §2).
-- Any later migration that adds an analytics view must GRANT SELECT to
-- scic_reader explicitly (allowlist; no default privileges for the reader).

-- ----------------------------------------------------- lock down PUBLIC
REVOKE ALL ON SCHEMA public, ops, analytics, knowledge, app, audit FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public, ops, analytics, knowledge, app, audit FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA analytics FROM PUBLIC;

DO $$
BEGIN
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO scic_app, scic_reader', current_database());
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO scic_app', current_database());
END
$$;

-- ----------------------------------------------------------- scic_app
-- public: needed for pgvector types/operators used by knowledge.chunks.
GRANT USAGE ON SCHEMA public, ops, analytics, knowledge, app, audit TO scic_app;

GRANT SELECT ON ALL TABLES IN SCHEMA ops TO scic_app;
GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO scic_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA analytics TO scic_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA knowledge TO scic_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA app TO scic_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA app, knowledge TO scic_app;

-- audit is append-only for the runtime role.
REVOKE ALL ON ALL TABLES IN SCHEMA audit FROM scic_app;
GRANT SELECT, INSERT ON audit.events TO scic_app;
GRANT USAGE ON SEQUENCE audit.events_id_seq TO scic_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA ops       GRANT SELECT ON TABLES TO scic_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA analytics GRANT SELECT ON TABLES TO scic_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA knowledge GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO scic_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA app       GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO scic_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA app, knowledge GRANT USAGE, SELECT ON SEQUENCES TO scic_app;

-- -------------------------------------------------------- scic_reader
REVOKE ALL ON SCHEMA public, ops, app, audit, knowledge FROM scic_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA public, ops, app, audit, knowledge, analytics FROM scic_reader;

GRANT USAGE ON SCHEMA analytics TO scic_reader;
GRANT SELECT ON
    analytics.v_shipment_performance,
    analytics.v_po_line_performance,
    analytics.v_supplier_scorecard,
    analytics.v_inventory_latest,
    analytics.v_inventory_risk_7d,
    analytics.v_po_open_risk,
    analytics.v_daily_kpi_trend
TO scic_reader;
-- Functions referenced inside the views are checked against the caller.
GRANT EXECUTE ON FUNCTION analytics.as_of_date() TO scic_reader;
GRANT EXECUTE ON FUNCTION analytics.score_band(numeric, numeric, bigint) TO scic_reader;
