import base64
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from models.job import Job
from repositories.job import SqlJobRepository
from repositories.organization import SqlOrganizationRepository
from repositories.audit_logs import AuditLogRepository
from services.authorization import (
    build_authorization_context_from_principal,
    has_any_role,
    is_global_administrator,
)
from services.job import JobService
from services.local_auth import get_request_principal
from services.employer_identity import resolve_employer_principal


router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_job_repository = SqlJobRepository()
_job_service = JobService(_job_repository)
_organization_repository = SqlOrganizationRepository()
_audit_log_repository = AuditLogRepository()



class JobRequest(BaseModel):
    organization_id: str
    title: str
    description: str = ""
    employment_type: str = ""
    location: str = ""
    country: str = ""
    status: str = "draft"
    number_of_positions: int | None = None
    working_hours: str = ""
    benefits: str = ""
    published_at: datetime | None = None
    closing_at: datetime | None = None

    # Overseas recruitment core fields
    requisition_number: str = ""
    employer_name: str = ""
    employer_country: str = ""
    employer_city: str = ""
    trade_skill_category: str = ""
    industry_sector: str = ""
    gender_requirement: str = ""
    minimum_age: int | None = None
    maximum_age: int | None = None
    contract_duration: str = ""
    work_location: str = ""
    project_name: str = ""


class ApplicationDeadlineUpdate(BaseModel):
    organization_id: str
    closing_at: datetime


def get_job_authorization_context(
    request: Request,
    allowed_roles=None,
):
    principal = get_request_principal(request)
    principal = resolve_employer_principal(principal)

    if not principal or not principal.get("id"):
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    memberships = _organization_repository.get_active_memberships(
        principal["id"],
    )
    context = build_authorization_context_from_principal(
        principal,
        memberships,
    )

    if allowed_roles is None:
        allowed_roles = {
            "Employer Manager",
            "HR Manager",
            "Administrator",
        }

    if not has_any_role(context, allowed_roles):
        raise HTTPException(
            status_code=403,
            detail="Recruitment management role is required",
        )

    return context


def _require_organization_access(
    request: Request,
    organization_id: str,
    allowed_roles=None,
):
    context = get_job_authorization_context(
        request,
        allowed_roles=allowed_roles,
    )

    if is_global_administrator(context):
        return context

    if organization_id not in context.organization_ids:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized for this organization",
        )

    return context


@router.get("")
async def list_jobs(
    organization_id: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
        allowed_roles={
            "Employer",
            "Employer Manager",
            "HR Manager",
            "Administrator",
        },
    )
    jobs = _job_service.list_jobs(organization_id)

    return {
        "jobs": [
            job.__dict__
            for job in jobs
        ]
    }


@router.get("/{job_id}")
async def get_job(
    job_id: str,
    organization_id: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
        allowed_roles={
            "Employer",
            "Employer Manager",
            "HR Manager",
            "Administrator",
        },
    )
    job = _job_service.get_job(
        organization_id,
        job_id,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    return {
        "job": job.__dict__
    }


@router.patch("/{job_id}/application-deadline")
async def extend_application_deadline(
    job_id: str,
    payload: ApplicationDeadlineUpdate,
    request: Request,
):
    context = _require_organization_access(
        request,
        payload.organization_id,
    )
    principal = get_request_principal(request) or {}

    existing = _job_service.get_job(
        payload.organization_id,
        job_id,
    )

    if existing is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    if existing.status != "open":
        raise HTTPException(
            status_code=400,
            detail="Application date can only be extended for an open job",
        )

    if existing.closing_at is None:
        raise HTTPException(
            status_code=400,
            detail="Job does not have an existing application deadline",
        )

    new_closing_at = payload.closing_at

    if new_closing_at.tzinfo is not None:
        new_closing_at = new_closing_at.astimezone(timezone.utc).replace(
            tzinfo=None
        )

    existing_closing_at = existing.closing_at

    if existing_closing_at.tzinfo is not None:
        existing_closing_at = existing_closing_at.astimezone(
            timezone.utc
        ).replace(tzinfo=None)

    if new_closing_at <= existing_closing_at:
        raise HTTPException(
            status_code=400,
            detail="New application date must be later than the current application date",
        )

    if new_closing_at <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(
            status_code=400,
            detail="New application date must be in the future",
        )

    updated = _job_service.extend_application_deadline(
        payload.organization_id,
        job_id,
        new_closing_at,
    )

    if updated is None:
        raise HTTPException(
            status_code=400,
            detail="Application deadline could not be extended",
        )

    _audit_log_repository.create_log(
        user_id=context.user_id,
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=payload.organization_id,
        event_type="job_opening",
        action="deadline_update",
        entity_type="job_opening",
        entity_id=str(updated.id),
        status="success",
        details={
            "title": updated.title,
            "previous_closing_at": (
                existing.closing_at.isoformat()
                if existing.closing_at
                else None
            ),
            "new_closing_at": (
                updated.closing_at.isoformat()
                if updated.closing_at
                else None
            ),
        },
    )

    return {
        "job": updated.__dict__,
        "message": "Application date extended",
    }


@router.post("")
async def create_job(
    payload: JobRequest,
    request: Request,
):
    context = _require_organization_access(
        request,
        payload.organization_id,
    )
    principal = get_request_principal(request) or {}

    job = Job(
        id="",
        organization_id=payload.organization_id,
        title=payload.title,
        description=payload.description or None,
        employment_type=payload.employment_type or None,
        location=payload.location or None,
        country=payload.country or None,
        status=payload.status,
        number_of_positions=payload.number_of_positions,
        working_hours=payload.working_hours or None,
        benefits=payload.benefits or None,
        published_at=payload.published_at,
        closing_at=payload.closing_at,
        requisition_number=payload.requisition_number or None,
        employer_name=payload.employer_name or None,
        employer_country=payload.employer_country or None,
        employer_city=payload.employer_city or None,
        trade_skill_category=payload.trade_skill_category or None,
        industry_sector=payload.industry_sector or None,
        gender_requirement=payload.gender_requirement or None,
        minimum_age=payload.minimum_age,
        maximum_age=payload.maximum_age,
        contract_duration=payload.contract_duration or None,
        work_location=payload.work_location or None,
        project_name=payload.project_name or None,
    )

    try:
        saved = _job_service.save_job(job)
    except Exception as exc:
        import traceback
        print("\n=== JOB UPDATE ERROR ===")
        print(repr(exc))
        traceback.print_exc()
        print("=== END JOB UPDATE ERROR ===\n")
        raise

    _audit_log_repository.create_log(
        user_id=context.user_id,
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=payload.organization_id,
        event_type="job_opening",
        action="create",
        entity_type="job_opening",
        entity_id=str(saved.id),
        status="success",
        details={
            "title": saved.title,
            "status": saved.status,
            "employment_type": saved.employment_type,
            "location": saved.location,
            "country": saved.country,
            "number_of_positions": saved.number_of_positions,
            "requisition_number": saved.requisition_number,
        },
    )

    return {
        "job": saved.__dict__,
        "message": "Job created",
    }


@router.put("/{job_id}")
async def update_job(
    job_id: str,
    payload: JobRequest,
    request: Request,
):
    context = _require_organization_access(
        request,
        payload.organization_id,
    )
    principal = get_request_principal(request) or {}

    existing = _job_service.get_job(
        payload.organization_id,
        job_id,
    )

    if existing is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    job = Job(
        id=job_id,
        organization_id=payload.organization_id,
        title=payload.title,
        description=payload.description or None,
        employment_type=payload.employment_type or None,
        location=payload.location or None,
        country=payload.country or None,
        status=payload.status,
        number_of_positions=payload.number_of_positions,
        working_hours=payload.working_hours or None,
        benefits=payload.benefits or None,
        published_at=payload.published_at,
        closing_at=payload.closing_at,
        requisition_number=payload.requisition_number or None,
        employer_name=payload.employer_name or None,
        employer_country=payload.employer_country or None,
        employer_city=payload.employer_city or None,
        trade_skill_category=payload.trade_skill_category or None,
        industry_sector=payload.industry_sector or None,
        gender_requirement=payload.gender_requirement or None,
        minimum_age=payload.minimum_age,
        maximum_age=payload.maximum_age,
        contract_duration=payload.contract_duration or None,
        work_location=payload.work_location or None,
        project_name=payload.project_name or None,
        created_at=existing.created_at,
        updated_at=existing.updated_at,
    )

    try:
        saved = _job_service.save_job(job)
    except Exception as exc:
        import traceback
        print("\n========== UPDATE JOB ERROR ==========")
        print(repr(exc))
        traceback.print_exc()
        print("=====================================\n")
        raise

    _audit_log_repository.create_log(
        user_id=context.user_id,
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=payload.organization_id,
        event_type="job_opening",
        action="update",
        entity_type="job_opening",
        entity_id=str(saved.id),
        status="success",
        details={
            "title": saved.title,
            "status": saved.status,
            "employment_type": saved.employment_type,
            "location": saved.location,
            "country": saved.country,
            "number_of_positions": saved.number_of_positions,
            "requisition_number": saved.requisition_number,
        },
    )

    return {
        "job": saved.__dict__,
        "message": "Job updated",
    }
