from fastapi import APIRouter, HTTPException, Query, Request

from repositories.audit_logs import AuditLogRepository
from repositories.organization import SqlOrganizationRepository
from services.authorization import (
    build_authorization_context_from_principal,
    is_global_administrator,
)
from services.local_auth import get_request_principal


router = APIRouter(
    prefix="/api/activity",
    tags=["activity"],
)


_audit_log_repository = AuditLogRepository()
_organization_repository = SqlOrganizationRepository()


def _get_activity_context(request: Request):
    principal = get_request_principal(request)

    if not principal or not principal.get("id"):
        raise HTTPException(
            status_code=401,
            detail="Authenticated user required",
        )

    memberships = _organization_repository.get_active_memberships(
        principal["id"]
    )
    context = build_authorization_context_from_principal(
        principal,
        memberships,
    )

    allowed_roles = {
        "Administrator",
        "HR Manager",
        "Employer Manager",
    }

    if not context.roles.intersection(allowed_roles):
        raise HTTPException(
            status_code=403,
            detail="Workplace activity access required",
        )

    return context

@router.get("")
def get_workplace_activity(
    request: Request,
    limit: int = Query(default=3, ge=1, le=10),
):
    context = _get_activity_context(request)

    if is_global_administrator(context):
        activities = _audit_log_repository.list_recent(limit=limit)
    else:
        activities = _audit_log_repository.list_recent_for_organizations(
            organization_ids=context.organization_ids,
            limit=limit,
        )

    return {
        "activities": activities,
    }
