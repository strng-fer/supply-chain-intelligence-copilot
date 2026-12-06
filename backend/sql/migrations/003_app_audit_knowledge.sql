-- 003: application, audit and knowledge tables.

-- ---------------------------------------------------------------- app
CREATE TABLE IF NOT EXISTS app.users (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username        text NOT NULL UNIQUE,
    display_name    text NOT NULL,
    role            text NOT NULL CHECK (role IN ('ADMIN', 'MANAGER', 'ANALYST', 'VIEWER')),
    password_hash   text NOT NULL,
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS app.copilot_sessions (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     bigint NOT NULL REFERENCES app.users (id),
    title       text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS copilot_sessions_user_idx ON app.copilot_sessions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS app.copilot_messages (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id  uuid NOT NULL REFERENCES app.copilot_sessions (id) ON DELETE CASCADE,
    role        text NOT NULL CHECK (role IN ('user', 'assistant')),
    content     text NOT NULL,
    answer      jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS copilot_messages_session_idx ON app.copilot_messages (session_id, created_at);

CREATE TABLE IF NOT EXISTS app.reports (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    created_by  bigint NOT NULL REFERENCES app.users (id),
    title       text NOT NULL,
    period_from date NOT NULL,
    period_to   date NOT NULL,
    filters     jsonb NOT NULL DEFAULT '{}'::jsonb,
    content     jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT reports_period_chk CHECK (period_from <= period_to)
);
CREATE INDEX IF NOT EXISTS reports_created_idx ON app.reports (created_at DESC);

CREATE TABLE IF NOT EXISTS app.recommendations (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    type                text NOT NULL CHECK (type IN
        ('REORDER_SUGGESTION', 'SUPPLIER_ESCALATION', 'DELIVERY_INVESTIGATION')),
    title               text NOT NULL,
    rationale           text NOT NULL DEFAULT '',
    target              jsonb NOT NULL DEFAULT '{}'::jsonb,
    evidence_refs       jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_message_id   uuid REFERENCES app.copilot_messages (id) ON DELETE SET NULL,
    status              text NOT NULL DEFAULT 'DRAFT' CHECK (status IN
        ('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'REJECTED', 'CANCELLED')),
    created_by          bigint NOT NULL REFERENCES app.users (id),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    version             integer NOT NULL DEFAULT 1 CHECK (version >= 1)
);
CREATE INDEX IF NOT EXISTS recommendations_status_idx ON app.recommendations (status, created_at DESC);

CREATE TABLE IF NOT EXISTS app.approval_events (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recommendation_id   uuid NOT NULL REFERENCES app.recommendations (id),
    from_status         text,
    to_status           text NOT NULL,
    action              text NOT NULL,
    comment             text,
    actor_id            bigint NOT NULL REFERENCES app.users (id),
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS approval_events_rec_idx ON app.approval_events (recommendation_id, created_at);

-- -------------------------------------------------------------- audit
-- No FK to app.users: audit rows must survive user changes.
CREATE TABLE IF NOT EXISTS audit.events (
    id          bigserial PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    request_id  text,
    user_id     bigint,
    username    text,
    role        text,
    event_type  text NOT NULL,
    resource    text,
    action      text,
    status      text,
    details     jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS audit_events_occurred_idx ON audit.events (occurred_at DESC);
CREATE INDEX IF NOT EXISTS audit_events_type_idx ON audit.events (event_type, occurred_at DESC);

-- ---------------------------------------------------------- knowledge
CREATE TABLE IF NOT EXISTS knowledge.documents (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_path     text NOT NULL,
    title           text NOT NULL,
    version         text NOT NULL,
    content_hash    text NOT NULL,
    access_roles    text[] NOT NULL DEFAULT ARRAY['ANALYST', 'MANAGER', 'ADMIN']::text[],
    is_active       boolean NOT NULL DEFAULT true,
    indexed_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT documents_source_version_key UNIQUE (source_path, version)
);

-- tsv uses the 'simple' config (language-neutral; SOPs mix Indonesian and
-- English). Query with to_tsquery/plainto_tsquery('simple', ...).
CREATE TABLE IF NOT EXISTS knowledge.chunks (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL REFERENCES knowledge.documents (id) ON DELETE CASCADE,
    chunk_index integer NOT NULL CHECK (chunk_index >= 0),
    section     text,
    content     text NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS
        (to_tsvector('simple'::regconfig, coalesce(section, '') || ' ' || content)) STORED,
    embedding   vector(1024),
    token_count integer,
    version     text NOT NULL,
    is_active   boolean NOT NULL DEFAULT true,
    CONSTRAINT chunks_document_index_key UNIQUE (document_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON knowledge.chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
    ON knowledge.chunks USING hnsw (embedding vector_cosine_ops);
