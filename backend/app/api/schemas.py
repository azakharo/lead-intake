import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import LeadStatus

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LeadCreate(BaseModel):
    contact_name: str = Field(min_length=1)
    email: str = Field(min_length=3)
    company_name: str = Field(min_length=1)
    company_domain: str | None = None
    raw_request: str = Field(min_length=1)
    telegram_user_id: int | None = None
    status: Literal["new", "rejected_auto"] = "new"

    @field_validator("contact_name", "company_name", "raw_request", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _EMAIL_RE.match(normalized):
            raise ValueError("Invalid email format")
        return normalized

    @field_validator("company_domain")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if normalized.startswith("http://"):
            normalized = normalized.removeprefix("http://")
        elif normalized.startswith("https://"):
            normalized = normalized.removeprefix("https://")
        normalized = normalized.rstrip("/")
        if not normalized:
            raise ValueError("company_domain must not be empty")
        return normalized

    def resolved_domain(self) -> str:
        if self.company_domain:
            return self.company_domain
        return self.email.rsplit("@", 1)[1]


class LeadUpdate(BaseModel):
    enrichment_data: dict[str, object] | None = None
    ai_score: int | None = Field(default=None, ge=1, le=100)
    ai_summary: str | None = None
    draft_proposal: str | None = None
    manager_message_id: int | None = None

    @field_validator("ai_summary", "draft_proposal", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class LeadDecision(BaseModel):
    action: Literal["approve", "reject"]


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    telegram_user_id: int | None
    manager_message_id: int | None
    contact_name: str
    email: str
    company_name: str
    company_domain: str
    raw_request: str
    enrichment_data: dict[str, object] | None
    ai_score: int | None
    ai_summary: str | None
    draft_proposal: str | None
    status: LeadStatus
    created_at: datetime
    updated_at: datetime


class LeadCreateResponse(LeadRead):
    duplicate: bool = False


class LeadDecisionResponse(LeadRead):
    onboarding_api_key: str | None = None
