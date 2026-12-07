"""Sends the real synthesis prompt for a question to the configured model and shows the raw reply.

Usage (from backend/, PYTHONPATH=.): python scripts/debug_synthesis.py "question"
"""
from __future__ import annotations

import json
import sys
import time

from scripts.measure_prompt import RecordingChat  # noqa: E402  (same folder helper)

from app.ai.graph import CopilotContext, run_graph
from app.ai.graph.nodes import _extract_json, _validate_synthesis
from app.ai.providers import get_chat_model, get_embedding_model
from app.ai.settings import ai_config
from app.analytics.filters import resolve_filters
from app.core.security import CurrentUser
from app.db.session import get_app_engine


def main() -> None:
    question = sys.argv[1]
    rec = RecordingChat()
    user = CurrentUser(id=0, username="debug", display_name="debug", role="ANALYST")
    with get_app_engine().connect() as conn:
        from sqlalchemy.orm import Session

        with Session(bind=conn) as session:
            filters = resolve_filters(session)
        run_graph(CopilotContext(question=question, user=user, filters=filters, response_mode="concise", chat=rec,
                                 embedder=get_embedding_model(), config=ai_config(), db=conn))
    messages = rec.messages[-1]
    started = time.perf_counter()
    raw = get_chat_model().complete(messages, json_mode=True, timeout_s=300)
    print(f"--- {time.perf_counter() - started:.1f}s, {len(raw)} chars ---")
    print(raw)
    parsed = _extract_json(raw)
    print("--- parsed:", "yes" if parsed else "NO")
    if parsed:
        print("keys:", list(parsed))
        print("valid:", _validate_synthesis(parsed) is not None)
        try:
            from app.ai.graph.nodes import SynthesisOutput

            SynthesisOutput.model_validate(parsed)
        except Exception as exc:  # show the exact validation error
            print("validation error:", json.dumps(str(exc))[:800])


if __name__ == "__main__":
    main()
