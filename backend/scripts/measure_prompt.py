"""Prints the size of the synthesis prompt the Copilot would send for a question (no LLM call).

Usage (from backend/): python scripts/measure_prompt.py "Mengapa shipment terlambat meningkat?"
Token count is estimated as characters / 3.5 (rough for mixed Indonesian/JSON text).
"""
from __future__ import annotations

import sys

from app.ai.graph import CopilotContext, run_graph
from app.ai.providers import get_embedding_model
from app.ai.providers.base import ModelUnavailable
from app.ai.settings import ai_config
from app.analytics.filters import resolve_filters
from app.core.security import CurrentUser
from app.db.session import get_app_engine


class RecordingChat:
    """Captures the messages, then behaves like an unavailable model."""

    def __init__(self) -> None:
        self.messages: list[list[dict]] = []

    def complete(self, messages, *, json_mode=True, timeout_s=None):
        self.messages.append(messages)
        raise ModelUnavailable("recording only", provider="recorder", model="none", reason="unavailable")

    def info(self):
        return {"provider": "recorder", "model": "none"}

    def health(self):
        return False


def main() -> None:
    question = sys.argv[1] if len(sys.argv) > 1 else "Mengapa shipment terlambat meningkat?"
    user = CurrentUser(id=0, username="measure", display_name="measure", role="ANALYST")
    chat = RecordingChat()
    with get_app_engine().connect() as conn:
        from sqlalchemy.orm import Session

        with Session(bind=conn) as session:
            filters = resolve_filters(session)
        ctx = CopilotContext(question=question, user=user, filters=filters, response_mode="concise", chat=chat,
                             embedder=get_embedding_model(), config=ai_config(), db=conn)
        run_graph(ctx)
    for msgs in chat.messages:
        total = sum(len(m["content"]) for m in msgs)
        print(f"call: {len(msgs)} messages, {total} chars, ~{int(total / 3.5)} tokens")
        for m in msgs:
            print(f"  {m['role']}: {len(m['content'])} chars")
        if "--show" in sys.argv:
            print(msgs[-1]["content"])


if __name__ == "__main__":
    main()
