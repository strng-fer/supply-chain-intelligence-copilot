#!/bin/sh
# Prepares the demo database, then starts the API.
#   1. apply migrations (idempotent)
#   2. seed synthetic CSVs + demo users (idempotent; skipped when SCIC_SKIP_SEED=1)
#   3. index SOP Markdown (lexical always; embeddings when the model is reachable)
set -e

python -m app.db.migrate

if [ "${SCIC_SKIP_SEED:-0}" != "1" ]; then
  python -m app.db.seed --data-dir /app/data/generated
fi

# Indexing must not block the dashboard: failures are logged and the API still starts.
python -m app.knowledge.index || echo "knowledge indexing failed; Copilot SOP search may be empty" >&2

exec "$@"
