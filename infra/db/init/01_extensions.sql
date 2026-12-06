-- Runs once when the volume is first initialised. Schema, roles and grants
-- are owned by backend/sql/migrations (python -m app.db.migrate).
CREATE EXTENSION IF NOT EXISTS vector;
