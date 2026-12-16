import base64
import json

from fastapi import APIRouter, HTTPException, Query, Request

from repositories.employer_dashboard import SqlEmployerDashboardRepository
from repositories.organization import SqlOrganizationRepository
from repositories.external_identity import SqlExternalIdentityMappingRepository
from services.authorization import build_authorization_context, has_any_role
from services.local_auth import (
    TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
    TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    get_request_principal,
    is_employer_external_principal,
    has_external_employer_manager_group,
)
from services.employer_dashboard import EmployerDashboardService


router = APIRouter(prefix="/api/employer", tags=["employer"])

_organization_repository = SqlOrganizationRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection
)
_dashboard_repository = SqlEmployerDashboardRepository()
_service = EmployerDashboardService(_dashboard_repository)


AUTHORIZATION_GROUPS = {
    "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
    "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
    "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
    "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
}


def _get_principal(request: Request) -> tuple[str, str, set[str], dict]:
    principal = get_request_principal(request)

    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    principal_id = principal.get("id")
    if not principal_id:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    # Use the normalized claims provided by local_auth.
    claims = principal.get("claims", [])

    def raw_claim_values(claim_type):
        return {
            str(claim.get("val"))
            for claim in claims
            if isinstance(claim, dict)
            and claim.get("typ") == claim_type
            and claim.get("val")
        }

    group_ids = set(principal.get("groups") or [])
    token_roles = set(principal.get("roles") or [])

    if not group_ids:
        group_ids = raw_claim_values("groups")
    if not token_roles:
        token_roles = raw_claim_values("roles")

    role_aliases = {
        "Employer.Manager": "Employer Manager",
    }

    roles = {
        role_aliases.get(role, role)
        for role in token_roles
    }

    for role, group_id in AUTHORIZATION_GROUPS.items():
        if group_id in group_ids:
            roles.add(role)

    if not roles:
        roles.add("Employee")

    employer_name = (
        principal.get("name")
        or principal.get("email")
        or "Employer"
    )

    return principal_id, employer_name, roles, principal

@router.get("/dashboard")
async def get_employer_dashboard(
    request: Request,
    organization_id: str | None = Query(default=None),
):
    principal_id, employer_name, roles, principal = _get_principal(request)

    if str(principal.get("tenant_id") or "").lower() == (
        TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID.lower()
    ):
        if not is_employer_external_principal(principal):
            raise HTTPException(
                status_code=401,
                detail="Employer External ID application audience is invalid",
            )

        external_object_id = str(principal.get("object_id") or "").strip()
        if not external_object_id:
            raise HTTPException(
                status_code=401,
                detail="Employer External ID object identity is missing",
            )

        mapping = _identity_mapping_repository.get_mapping(
            provider=TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
            tenant_id=TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
            external_object_id=external_object_id,
        )
        if mapping is None:
            raise HTTPException(
                status_code=403,
                detail=(
                    "Employer external identity has not been linked "
                    "to an application account"
                ),
            )
        if str(mapping.get("status", "")).lower() != "active":
            raise HTTPException(
                status_code=403,
                detail="Employer identity mapping is not active",
            )

        application_user_id = str(mapping.get("application_user_id") or "").strip()
        if not application_user_id:
            raise HTTPException(
                status_code=403,
                detail="Employer identity is not linked to an application account",
            )

        is_external_manager = has_external_employer_manager_group(principal)
        permitted_membership_roles = (
            {"employer manager", "employer.manager"}
            if is_external_manager
            else {"employer"}
        )
        memberships = tuple(
            membership
            for membership in _organization_repository.get_active_memberships(
                application_user_id
            )
            if str(getattr(membership, "role", "")).strip().casefold()
            in permitted_membership_roles
            and str(getattr(membership, "status", "")).strip().casefold()
            == "active"
        )
        if not memberships:
            required_role = (
                "Employer Manager"
                if is_external_manager
                else "Employer"
            )
            raise HTTPException(
                status_code=403,
                detail=f"An active {required_role} organization membership is required",
            )

        principal_id = application_user_id
        roles = {"Employer Manager"} if is_external_manager else {"Employer"}
    else:
        memberships = _organization_repository.get_active_memberships(
            principal_id
        )

    context = build_authorization_context(
        user_id=principal_id,
        roles=roles,
        memberships=memberships,
    )

    if not has_any_role(
        context,
        {"Employer", "Employer Manager", "HR Manager", "Administrator"},
    ):
        raise HTTPException(
            status_code=403,
            detail="Required employer portal role",
        )

    selected_organization_id = str(organization_id or "").strip()
    if not selected_organization_id:
        raise HTTPException(
            status_code=400,
            detail="A selected organization is required",
        )

    active_organizations = _organization_repository.list_active_organizations()
    if not any(
        str(getattr(organization, "id", "")) == selected_organization_id
        for organization in active_organizations
    ):
        raise HTTPException(
            status_code=404,
            detail="Selected organization was not found or is inactive",
        )

    try:
        dashboard = _service.get_dashboard(
            context=context,
            employer_name=employer_name,
            organization_id=selected_organization_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    return {
        "employer_name": dashboard.employer_name,
        "organization_name": dashboard.organization_name,
        "stats": {
            "active_jobs": dashboard.stats.active_jobs,
            "new_applications": dashboard.stats.new_applications,
            "candidates_pipeline": dashboard.stats.candidates_pipeline,
            "interviews_upcoming": dashboard.stats.interviews_upcoming,
        },
        "pipeline": {
            "applied": dashboard.pipeline.applied,
            "screening": dashboard.pipeline.screening,
            "interview": dashboard.pipeline.interview,
            "trade_test": dashboard.pipeline.trade_test,
            "medical": dashboard.pipeline.medical,
            "visa_processing": dashboard.pipeline.visa_processing,
            "ticketing": dashboard.pipeline.ticketing,
            "onboarding": dashboard.pipeline.onboarding,
            "deployment": dashboard.pipeline.deployment,
            "completed": dashboard.pipeline.completed,
        },
    }
