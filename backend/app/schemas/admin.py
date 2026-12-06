from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class AuditEvent(BaseModel):
    id: int
    occurred_at: datetime
    request_id: str | None
    user_id: int | None
    username: str | None
    role: str | None
    event_type: str
    resource: str | None
    action: str | None
    status: str | None
    details: dict[str, Any]


class AuditPage(BaseModel):
    items: list[AuditEvent]
    total: int
    page: int
    page_size: int


class AdminUser(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    is_demo_account: bool
    created_at: datetime


class AdminUsersResponse(BaseModel):
    items: list[AdminUser]
    total: int


class MigrationInfo(BaseModel):
    filename: str
    applied_at: datetime | None = None


class DatabaseStatus(BaseModel):
    status: str
    as_of_date: date | None
    dataset_name: str | None
    dataset_generated_at: str | None
    row_counts: dict[str, int]
    migrations_on_disk: list[str]
    migrations_applied: list[MigrationInfo] | None
    migrations_note: str | None


class LlmStatus(BaseModel):
    provider: str
    model: str
    base_url_host: str | None
    configured: bool
    embedding_provider: str
    embedding_model: str
    embedding_configured: bool


class AdminSystemResponse(BaseModel):
    app: dict[str, Any]
    database: DatabaseStatus
    llm: LlmStatus
    limits: dict[str, int]
