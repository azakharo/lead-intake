import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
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

router = APIRouter(prefix="/api/v1/leads", tags=["leads"])

TERMINAL_STATUSES = {LeadStatus.approved, LeadStatus.rejected}


def _get_lead_or_404(db: Session, lead_id: uuid.UUID) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )
    return lead


@router.post("", response_model=LeadCreateResponse)
def create_lead(
    payload: LeadCreate,
    response: Response,
    db: Session = Depends(get_db),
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
        contact_name=payload.contact_name.strip(),
        email=payload.email,
        company_name=payload.company_name.strip(),
        company_domain=domain,
        raw_request=payload.raw_request.strip(),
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


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(
    lead_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> Lead:
    return _get_lead_or_404(db, lead_id)


@router.patch("/{lead_id}", response_model=LeadRead)
def update_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdate,
    db: Session = Depends(get_db),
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


@router.post("/{lead_id}/decision", response_model=LeadDecisionResponse)
def decide_lead(
    lead_id: uuid.UUID,
    payload: LeadDecision,
    db: Session = Depends(get_db),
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
