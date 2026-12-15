from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from repositories.application import SqlApplicationRepository
from repositories.audit_logs import AuditLogRepository
from repositories.organization import SqlOrganizationRepository
from repositories.visa_processing import SqlVisaProcessingRepository

from services.authorization import (
    build_authorization_context,
    is_global_administrator,
)
from repositories.external_identity import (
    SqlExternalIdentityMappingRepository,
)
from services.identity_resolution import resolve_application_user_id
from services.local_auth import get_request_principal
from services.visa_processing import VisaProcessingService


router = APIRouter(
    prefix="/api/visa-processing",
    tags=["visa-processing"],
)

_visa_processing_repository = SqlVisaProcessingRepository()
_visa_processing_service = VisaProcessingService(
    _visa_processing_repository,
)

_application_repository = SqlApplicationRepository()
_organization_repository = SqlOrganizationRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection,
)
_audit_log_repository = AuditLogRepository()


class VisaProcessingCreateRequest(BaseModel):
    application_id: str
    visa_type: str | None = None
    visa_number: str | None = None
    application_number: str | None = None
    submission_date: date | None = None
    approval_date: date | None = None
    expiry_date: date | None = None
    status: str = "Pending"
    sponsor_name: str | None = None
    sponsor_reference: str | None = None
    notes: str | None = None


class VisaProcessingUpdateRequest(BaseModel):
    visa_type: str | None = None
    visa_number: str | None = None
    application_number: str | None = None
    submission_date: date | None = None
    approval_date: date | None = None
    expiry_date: date | None = None
    status: str | None = None
    sponsor_name: str | None = None
    sponsor_reference: str | None = None
    notes: str | None = None


EMPLOYER_MANAGER_GROUP_ID = (
    "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"
)

HR_MANAGER_GROUP_ID = (
    "9a977cf0-7c9f-4024-9415-357a8a4292bc"
)

ADMINISTRATOR_GROUP_ID = (
    "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"
)


def _claim_values(
    claims: list[dict],
    claim_type: str,
) -> set[str]:
    return {
        str(claim.get("val"))
        for claim in claims
        if claim.get("typ") == claim_type
        and claim.get("val")
    }


def _get_authorization_context(
    request: Request,
):
    principal = get_request_principal(request)

    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    user_id = resolve_application_user_id(
        principal,
        _identity_mapping_repository,
    )

    claims = principal.get("claims", [])
    group_ids = _claim_values(claims, "groups")
    token_roles = _claim_values(claims, "roles")

    roles = set(token_roles)

    if EMPLOYER_MANAGER_GROUP_ID in group_ids:
        roles.add("Employer Manager")

    if HR_MANAGER_GROUP_ID in group_ids:
        roles.add("HR Manager")

    if ADMINISTRATOR_GROUP_ID in group_ids:
        roles.add("Administrator")

    memberships = _organization_repository.get_active_memberships(
        user_id,
    )

    return build_authorization_context(
        user_id=user_id,
        roles=roles,
        memberships=memberships,
    )


def _require_organization_access(
    request: Request,
    organization_id: str,
):
    context = _get_authorization_context(request)

    allowed_roles = {
        "Employer Manager",
        "HR Manager",
        "Administrator",
    }

    if not is_global_administrator(context) and not (
        context.roles.intersection(allowed_roles)
    ):
        raise HTTPException(
            status_code=403,
            detail="Recruitment management role is required",
        )

    if (
        not is_global_administrator(context)
        and organization_id not in context.organization_ids
    ):
        raise HTTPException(
            status_code=403,
            detail="User is not authorized for this organization",
        )

    return context


@router.post("")
async def create_visa_processing(
    payload: VisaProcessingCreateRequest,
    organization_id: str,
    request: Request,
):
    context = _require_organization_access(
        request,
        organization_id,
    )

    application = _application_repository.get_application(
        organization_id,
        payload.application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found for this organization",
        )

    try:
        visa_processing = _visa_processing_service.create(
            organization_id=organization_id,
            application_id=payload.application_id,
            visa_type=payload.visa_type,
            visa_number=payload.visa_number,
            application_number=payload.application_number,
            submission_date=payload.submission_date,
            approval_date=payload.approval_date,
            expiry_date=payload.expiry_date,
            status=payload.status,
            sponsor_name=payload.sponsor_name,
            sponsor_reference=payload.sponsor_reference,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    principal = get_request_principal(request) or {}

    _audit_log_repository.create_log(
        user_id=context.user_id,
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=organization_id,
        event_type="visa_processing",
        action="create",
        entity_type="visa_processing",
        entity_id=str(visa_processing.id),
        status="success",
        details={
            "application_id": str(payload.application_id),
            "status": payload.status,
        },
    )

    return {
        "visa_processing": visa_processing.__dict__
    }


@router.get("/application/{application_id}")
async def list_visa_processings(
    application_id: str,
    organization_id: str,
    request: Request,
):
    context = _require_organization_access(
        request,
        organization_id,
    )

    application = _application_repository.get_application(
        organization_id,
        application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found for this organization",
        )

    records = _visa_processing_service.list_by_application(
        organization_id,
        application_id,
    )

    return {
        "visa_processings": [
            item.__dict__
            for item in records
        ]
    }


@router.get("/{visa_processing_id}")
async def get_visa_processing(
    visa_processing_id: str,
    organization_id: str,
    request: Request,
):
    context = _require_organization_access(
        request,
        organization_id,
    )

    visa_processing = _visa_processing_service.get(
        organization_id,
        visa_processing_id,
    )

    if visa_processing is None:
        raise HTTPException(
            status_code=404,
            detail="Visa processing record not found",
        )

    application = _application_repository.get_application(
        organization_id,
        visa_processing.application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Visa processing record not found",
        )

    return {
        "visa_processing": visa_processing.__dict__
    }


@router.put("/{visa_processing_id}")
async def update_visa_processing(
    visa_processing_id: str,
    payload: VisaProcessingUpdateRequest,
    organization_id: str,
    request: Request,
):
    context = _require_organization_access(
        request,
        organization_id,
    )

    existing = _visa_processing_service.get(
        organization_id,
        visa_processing_id,
    )

    if existing is None:
        raise HTTPException(
            status_code=404,
            detail="Visa processing record not found",
        )

    try:
        updated = _visa_processing_service.update(
            organization_id=organization_id,
            visa_processing_id=visa_processing_id,
            visa_type=payload.visa_type,
            visa_number=payload.visa_number,
            application_number=payload.application_number,
            submission_date=payload.submission_date,
            approval_date=payload.approval_date,
            expiry_date=payload.expiry_date,
            status=payload.status,
            sponsor_name=payload.sponsor_name,
            sponsor_reference=payload.sponsor_reference,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    principal = get_request_principal(request) or {}

    _audit_log_repository.create_log(
        user_id=context.user_id,
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=organization_id,
        event_type="visa_processing",
        action="update",
        entity_type="visa_processing",
        entity_id=str(visa_processing_id),
        status="success",
        details={
            "application_id": str(existing.application_id),
            "previous_status": existing.status,
            "new_status": (
                payload.status
                if payload.status is not None
                else existing.status
            ),
        },
    )

    return {
        "visa_processing": updated.__dict__
    }
