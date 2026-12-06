"""Recommendation state machine (CONTRACTS §7). Pure: no I/O."""
from __future__ import annotations

from enum import Enum

TYPES = ("REORDER_SUGGESTION", "SUPPLIER_ESCALATION", "DELIVERY_INVESTIGATION")
STATUSES = ("DRAFT", "PENDING_REVIEW", "APPROVED", "REJECTED", "CANCELLED")
SIMULATED_NOTICE = "Disetujui dalam workflow demo — tidak ada tindakan ke sistem eksternal."


class Action(str, Enum):
    CREATE = "CREATE"
    SUBMIT = "SUBMIT"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_REVISION = "REQUEST_REVISION"
    CANCEL = "CANCEL"


# (action, from_status) -> to_status. Anything else is INVALID_TRANSITION (409).
TRANSITIONS: dict[tuple[Action, str], str] = {
    (Action.SUBMIT, "DRAFT"): "PENDING_REVIEW",
    (Action.APPROVE, "PENDING_REVIEW"): "APPROVED",
    (Action.REJECT, "PENDING_REVIEW"): "REJECTED",
    (Action.REQUEST_REVISION, "PENDING_REVIEW"): "DRAFT",
    (Action.CANCEL, "DRAFT"): "CANCELLED",
    (Action.CANCEL, "PENDING_REVIEW"): "CANCELLED",
}
COMMENT_REQUIRED = frozenset({Action.REJECT, Action.REQUEST_REVISION})
DECISIONS = (Action.APPROVE, Action.REJECT, Action.REQUEST_REVISION)


def next_status(action: Action, current: str) -> str | None:
    return TRANSITIONS.get((action, current))


def allowed_actions(current: str) -> list[str]:
    return [a.value for (a, s) in TRANSITIONS if s == current]
