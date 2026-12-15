from fastapi import HTTPException

from repositories.external_identity import (
    SqlExternalIdentityMappingRepository,
)
from services.local_auth import (
    TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
    TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    is_employer_external_principal,
)


def resolve_application_user_id(
    principal: dict,
    identity_mapping_repository: SqlExternalIdentityMappingRepository,
) -> str:
    """Resolve a principal to its canonical application user ID.

    Employer External ID identities must have the configured tenant,
    object ID and audience, plus an active administrator-verified mapping.
    They must never fall back to their external object ID.

    Other authenticated workforce identities retain their principal ID.
    """
    if not isinstance(principal, dict):
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    principal_id = str(principal.get("id") or "").strip()
    tenant_id = str(principal.get("tenant_id") or "").strip()

    if tenant_id.casefold() == (
        TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID.casefold()
    ):
        if not is_employer_external_principal(principal):
            raise HTTPException(
                status_code=403,
                detail="Invalid Employer External ID identity",
            )

        external_object_id = str(
            principal.get("object_id") or ""
        ).strip()

        mapping = identity_mapping_repository.get_mapping(
            provider=TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
            tenant_id=TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
            external_object_id=external_object_id,
        )

        if not mapping:
            raise HTTPException(
                status_code=403,
                detail="Employer external identity mapping is required",
            )

        if str(mapping.get("status") or "").strip().casefold() != "active":
            raise HTTPException(
                status_code=403,
                detail="Employer external identity mapping is not active",
            )

        canonical_user_id = str(
            mapping.get("application_user_id") or ""
        ).strip()

        if not canonical_user_id:
            raise HTTPException(
                status_code=403,
                detail="Employer external identity mapping has no application user",
            )

        return canonical_user_id

    if not principal_id:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    return principal_id
