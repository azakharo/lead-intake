import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas import (
    LeadCreate,
    LeadCreateResponse,
    LeadDecision,
    LeadDecisionResponse,
    LeadRead,
    LeadUpdate,
)
from app.db.models import Lead, LeadStatus
from app.db.session import get_db

# Только для документации OpenAPI: Swagger UI покажет кнопку Authorize.
# Реальную проверку заголовка выполняет middleware в app.main.
api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    scheme_name="ApiKeyAuth",
    description="Статический ключ из `BACKEND_API_KEY`.",
)

router = APIRouter(
    prefix="/api/v1/leads",
    tags=["leads"],
    dependencies=[Security(api_key_header)],
)

TERMINAL_STATUSES = {LeadStatus.approved, LeadStatus.rejected}

LeadId = Annotated[uuid.UUID, Path(description="UUID лида")]
DbSession = Annotated[Session, Depends(get_db)]


def _get_lead_or_404(db: Session, lead_id: uuid.UUID) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    return lead


@router.post(
    "",
    response_model=LeadCreateResponse,
    summary="Создать заявку (лид)",
    description=(
        "Нормализует `email` и определяет `company_domain` из email, "
        "если домен не передан. Идемпотентно: при дубликате по `email` "
        "или `company_domain` возвращает `200` с существующим лидом "
        "и `duplicate=true`."
    ),
    responses={
        status.HTTP_200_OK: {
            "model": LeadCreateResponse,
            "description": "Лид уже существует (дубликат)",
        },
        status.HTTP_201_CREATED: {
            "model": LeadCreateResponse,
            "description": "Лид создан",
        },
    },
)
def create_lead(
    payload: LeadCreate,
    response: Response,
    db: DbSession,
) -> LeadCreateResponse:
    domain = payload.resolved_domain()

    existing = db.scalar(
        select(Lead).where(
            or_(Lead.email == payload.email, Lead.company_domain == domain)
        )
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return LeadCreateResponse(
            **LeadRead.model_validate(existing).model_dump(),
            duplicate=True,
        )

    lead = Lead(
        contact_name=payload.contact_name,
        email=payload.email,
        company_name=payload.company_name,
        company_domain=domain,
        raw_request=payload.raw_request,
        telegram_user_id=payload.telegram_user_id,
        status=LeadStatus(payload.status),
    )
    db.add(lead)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(Lead).where(
                or_(Lead.email == payload.email, Lead.company_domain == domain)
            )
        )
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return LeadCreateResponse(
            **LeadRead.model_validate(existing).model_dump(),
            duplicate=True,
        )

    db.refresh(lead)
    response.status_code = status.HTTP_201_CREATED
    return LeadCreateResponse(
        **LeadRead.model_validate(lead).model_dump(),
        duplicate=False,
    )


@router.get(
    "/{lead_id}",
    response_model=LeadRead,
    summary="Получить лид по ID",
    responses={status.HTTP_404_NOT_FOUND: {"description": "Лид не найден"}},
)
def get_lead(
    lead_id: LeadId,
    db: DbSession,
) -> Lead:
    return _get_lead_or_404(db, lead_id)


@router.patch(
    "/{lead_id}",
    response_model=LeadRead,
    summary="Сохранить обогащение и AI-скоринг",
    description=(
        "Частично обновляет поля лида и переводит его в статус "
        "`pending_approval`. Запрещено для лидов в статусах `approved`, "
        "`rejected`, `rejected_auto`."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "Лид не найден"},
        status.HTTP_409_CONFLICT: {
            "description": "Лид в статусе, который нельзя обновить",
        },
    },
)
def update_lead(
    lead_id: LeadId,
    payload: LeadUpdate,
    db: DbSession,
) -> Lead:
    lead = _get_lead_or_404(db, lead_id)
    if lead.status in TERMINAL_STATUSES or lead.status == LeadStatus.rejected_auto:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Lead in status '{lead.status.value}' cannot be updated",
        )

    for field in payload.model_fields_set:
        setattr(lead, field, getattr(payload, field))
    lead.status = LeadStatus.pending_approval

    db.commit()
    db.refresh(lead)
    return lead


@router.post(
    "/{lead_id}/decision",
    response_model=LeadDecisionResponse,
    summary="Зафиксировать решение менеджера",
    description=(
        "`approve` переводит лид в `approved` и возвращает `onboarding_api_key`. "
        "`reject` переводит лид в `rejected`. Повторное решение по терминальному "
        "статусу возвращает `409`."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "Лид не найден"},
        status.HTTP_409_CONFLICT: {
            "description": "Лид уже имеет терминальный статус",
        },
    },
)
def decide_lead(
    lead_id: LeadId,
    payload: LeadDecision,
    db: DbSession,
) -> LeadDecisionResponse:
    lead = _get_lead_or_404(db, lead_id)
    if lead.status in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Lead already has terminal status '{lead.status.value}'",
        )

    onboarding_api_key: str | None = None
    if payload.action == "approve":
        lead.status = LeadStatus.approved
        onboarding_api_key = secrets.token_urlsafe(32)
    else:
        lead.status = LeadStatus.rejected

    db.commit()
    db.refresh(lead)
    return LeadDecisionResponse(
        **LeadRead.model_validate(lead).model_dump(),
        onboarding_api_key=onboarding_api_key,
    )
