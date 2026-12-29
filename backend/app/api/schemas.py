import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import LeadStatus

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LeadCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "contact_name": "Ivan Petrov",
                    "email": "ivan@acme.io",
                    "company_name": "Acme LLC",
                    "raw_request": "Нужно автоматизировать обработку B2B-заявок",
                    "telegram_user_id": 123456789,
                }
            ]
        }
    )

    contact_name: str = Field(min_length=1, description="Контактное лицо")
    email: str = Field(
        min_length=3,
        description="Рабочий email; нормализуется к нижнему регистру",
    )
    company_name: str = Field(min_length=1, description="Название компании")
    company_domain: str | None = Field(
        default=None,
        description="Домен компании; если не указан, берётся из email",
    )
    raw_request: str = Field(min_length=1, description="Описание задачи клиента")
    telegram_user_id: int | None = Field(
        default=None,
        description="Telegram ID клиента для обратной связи",
    )
    status: Literal["new", "rejected_auto"] = Field(
        default="new",
        description="Начальный статус; `rejected_auto` для отсеянных заявок",
    )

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
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "enrichment_data": {
                        "title": "Acme — CRM-автоматизация",
                        "description": "Внедрение CRM для B2B",
                    },
                    "ai_score": 85,
                    "ai_summary": "Нужна автоматизация обработки заявок",
                    "ai_rationale": "Логистика, 400 документов/мес, конкретная задача",
                    "draft_proposal": "Здравствуйте, Иван! ...",
                    "manager_message_id": 555,
                }
            ]
        }
    )

    enrichment_data: dict[str, object] | None = Field(
        default=None,
        description="Данные обогащения с сайта компании",
    )
    ai_score: int | None = Field(
        default=None,
        ge=1,
        le=100,
        description="Оценка потенциала сделки (1-100)",
    )
    ai_summary: str | None = Field(default=None, description="Краткая суть задачи")
    ai_rationale: str | None = Field(
        default=None,
        description="Обоснование оценки по критериям rubric (ADR-0011)",
    )
    draft_proposal: str | None = Field(
        default=None,
        description="Черновик приветственного письма / КП",
    )
    manager_message_id: int | None = Field(
        default=None,
        description="ID карточки лида в чате менеджера для последующего редактирования",
    )

    @field_validator("ai_summary", "ai_rationale", "draft_proposal", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class LeadDecision(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"action": "approve"}]})

    action: Literal["approve", "reject"] = Field(
        description="Решение менеджера: `approve` или `reject`"
    )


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
    ai_rationale: str | None
    draft_proposal: str | None
    status: LeadStatus
    created_at: datetime
    updated_at: datetime


class LeadCreateResponse(LeadRead):
    duplicate: bool = False


class LeadDecisionResponse(LeadRead):
    onboarding_api_key: str | None = None
