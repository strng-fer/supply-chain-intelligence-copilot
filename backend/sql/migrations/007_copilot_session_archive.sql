-- 007: session archive, updated_at ordering, and persisted session summaries.

ALTER TABLE app.copilot_sessions
    ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS archived_at timestamptz,
    ADD COLUMN IF NOT EXISTS summary_json jsonb,
    ADD COLUMN IF NOT EXISTS summary_updated_at timestamptz;

UPDATE app.copilot_sessions s
SET updated_at = coalesce(
    (SELECT max(m.created_at) FROM app.copilot_messages m WHERE m.session_id = s.id),
    s.created_at
);

CREATE INDEX IF NOT EXISTS copilot_sessions_user_active_idx
    ON app.copilot_sessions (user_id, archived_at, updated_at DESC);
