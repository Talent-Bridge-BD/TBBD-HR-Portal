"""Canonical identity resolution for Employer External ID principals."""

from fastapi import HTTPException

from repositories.external_identity import (
    SqlExternalIdentityMappingRepository,
)
from repositories.organization import SqlOrganizationRepository
from services.local_auth import (
    TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
    TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    has_external_employer_manager_group,
    is_employer_external_principal,
)

_organization_repository = SqlOrganizationRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection
)


def resolve_employer_principal(principal):
    """Return a principal using its canonical application user ID.

    Non-Employer principals are returned unchanged.
    Employer External ID principals must have the correct audience,
    Employer Manager group, and an active external identity mapping.
    """
    if not principal:
        return principal

    tenant_id = str(principal.get("tenant_id") or "").strip()

    if tenant_id.casefold() != (
        TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID.casefold()
    ):
        return principal

    if not is_employer_external_principal(principal):
        raise HTTPException(
            status_code=401,
            detail="Employer External ID application audience is invalid",
        )

    if not has_external_employer_manager_group(principal):
        raise HTTPException(
            status_code=403,
            detail="External Employer Manager group membership is required",
        )

    external_object_id = str(
        principal.get("object_id") or ""
    ).strip()

    if not external_object_id:
        raise HTTPException(
            status_code=403,
            detail="Employer external identity is incomplete",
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

    if str(mapping.get("status") or "").casefold() != "active":
        raise HTTPException(
            status_code=403,
            detail="Employer external identity mapping is not active",
        )

    application_user_id = str(
        mapping.get("application_user_id") or ""
    ).strip()

    if not application_user_id:
        raise HTTPException(
            status_code=403,
            detail="Employer identity mapping has no application user",
        )

    resolved = dict(principal)
    resolved["id"] = application_user_id
    resolved["_employer_external_identity_resolved"] = True

    return resolved
