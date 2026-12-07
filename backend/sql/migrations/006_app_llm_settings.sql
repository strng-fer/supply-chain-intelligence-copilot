-- 006: runtime LLM settings and encrypted provider credentials.

CREATE TABLE IF NOT EXISTS app.llm_settings (
    id          smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    provider    text NOT NULL CHECK (provider IN ('ollama', 'openai', 'anthropic', 'deepseek', 'openai_compat')),
    model       text NOT NULL,
    base_url    text NOT NULL,
    temperature double precision NOT NULL DEFAULT 0.1 CHECK (temperature >= 0.0 AND temperature <= 2.0),
    updated_by  bigint REFERENCES app.users (id) ON DELETE SET NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS app.llm_provider_credentials (
    provider           text PRIMARY KEY CHECK (provider IN ('openai', 'anthropic', 'deepseek', 'openai_compat')),
    base_url           text,
    api_key_ciphertext text,
    api_key_hint       text,
    updated_by         bigint REFERENCES app.users (id) ON DELETE SET NULL,
    updated_at         timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON app.llm_settings, app.llm_provider_credentials FROM PUBLIC, scic_reader;
GRANT SELECT, INSERT, UPDATE, DELETE ON app.llm_settings, app.llm_provider_credentials TO scic_app;
