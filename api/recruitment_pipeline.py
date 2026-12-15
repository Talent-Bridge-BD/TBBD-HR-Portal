from fastapi import APIRouter, HTTPException, Request

from repositories.organization import SqlOrganizationRepository
from repositories.recruitment_pipeline import RecruitmentPipelineRepository
from repositories.external_identity import SqlExternalIdentityMappingRepository
from services.authorization import build_authorization_context
from services.local_auth import (
    TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
    TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    get_request_principal,
    has_external_employer_manager_group,
    is_employer_external_principal,
)

router = APIRouter(
    prefix="/api/recruitment",
    tags=["recruitment"],
)

_repository = RecruitmentPipelineRepository()
_organization_repository = SqlOrganizationRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection
)

AUTHORIZATION_GROUPS = {
    "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
    "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
    "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
    "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
}

ALLOWED_ROLES = {"Administrator", "HR Manager", "Employer Manager"}


def _get_principal(request: Request) -> tuple[str, set[str]]:
    principal = get_request_principal(request)

    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    principal_id = str(principal.get("id") or "").strip()

    if not principal_id:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    claims = principal.get("claims", [])

    def claim_values(claim_type: str) -> set[str]:
        return {
            str(claim.get("val"))
            for claim in claims
            if claim.get("typ") == claim_type and claim.get("val")
        }

    group_ids = claim_values("groups")
    token_roles = claim_values("roles")

    roles = set(token_roles)

    for role, group_id in AUTHORIZATION_GROUPS.items():
        if group_id in group_ids:
            roles.add(role)

    if not roles:
        roles.add("Employee")

    if "Employer Manager" in roles:
        tenant_id = str(principal.get("tenant_id") or "").strip()

        if tenant_id.casefold() != TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID.casefold():
            raise HTTPException(
                status_code=403,
                detail="Employer Manager access requires the configured External ID tenant",
            )

        if not is_employer_external_principal(principal):
            raise HTTPException(
                status_code=403,
                detail="Employer identity has an invalid tenant or audience",
            )

        if not has_external_employer_manager_group(principal):
            raise HTTPException(
                status_code=403,
                detail="Employer Manager group membership is required",
            )

        external_object_id = str(
            principal.get("object_id") or principal_id
        ).strip()

        mapping = _identity_mapping_repository.get_mapping(
            provider=TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
            tenant_id=TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
            external_object_id=external_object_id,
        )

        if mapping is None:
            raise HTTPException(
                status_code=403,
                detail="Employer identity is not linked to an application user",
            )

        if str(mapping.get("status") or "").casefold() != "active":
            raise HTTPException(
                status_code=403,
                detail="Employer identity mapping is not active",
            )

        application_user_id = str(
            mapping.get("application_user_id") or ""
        ).strip()

        if not application_user_id:
            raise HTTPException(
                status_code=403,
                detail="Employer identity mapping has no application user",
            )

        principal_id = application_user_id

    return principal_id, roles

@router.get("/pipeline")
def get_pipeline(request: Request):
    principal_id, roles = _get_principal(request)

    if not roles.intersection(ALLOWED_ROLES):
        raise HTTPException(
            status_code=403,
            detail="User is not authorized to view the recruitment pipeline",
        )

    memberships = _organization_repository.get_active_memberships(principal_id)

    context = build_authorization_context(
        user_id=principal_id,
        roles=roles,
        memberships=memberships,
    )

    return _repository.get_pipeline_counts(context)
