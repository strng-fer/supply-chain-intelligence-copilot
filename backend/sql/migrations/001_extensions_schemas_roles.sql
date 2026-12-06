-- 001: extensions, schemas, runtime roles (CONTRACTS §2).
-- Roles are cluster-wide; passwords are set by app.db.migrate from env after
-- migrations run (SCIC_APP_PASSWORD / SCIC_READER_PASSWORD).

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS knowledge;
CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS audit;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'scic_app') THEN
        CREATE ROLE scic_app LOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'scic_reader') THEN
        CREATE ROLE scic_reader LOGIN;
    END IF;
END
$$;

ALTER ROLE scic_app    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE scic_reader NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

-- AI Text-to-SQL role: read-only transactions, 5 s statement timeout.
ALTER ROLE scic_reader SET default_transaction_read_only = on;
ALTER ROLE scic_reader SET statement_timeout = 5000;
