import base64
import json
from typing import Any, Optional

import jwt
import requests
from fastapi import Request


TBBD_TENANT_ID = "319c9d59-c5f1-48d3-af49-4f959b5e02c1"
TBBD_CLIENT_ID = "16835108-56db-49f8-a566-a52bc0691cec"


TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID = (
    "c8573333-aad0-4a28-8e40-c20e17989f61"
)
TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID = (
    "d5079e97-35ed-47cb-8f20-3f86875751a4"
)
TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER = "TBBDEmployerExternalID"

ENTRA_ISSUER = (
    f"https://login.microsoftonline.com/"
    f"{TBBD_TENANT_ID}/v2.0"
)

ENTRA_JWKS_URL = (
    f"https://login.microsoftonline.com/"
    f"{TBBD_TENANT_ID}/discovery/v2.0/keys"
)

# Separate trust configuration for the TBBD External ID candidate tenant.
CANDIDATE_EXTERNAL_TENANT_ID = "c8573333-aad0-4a28-8e40-c20e17989f61"

# Backward-compatible name used by main.py for the shared external tenant.
TBBD_EXTERNAL_ID_TENANT_ID = CANDIDATE_EXTERNAL_TENANT_ID
CANDIDATE_EXTERNAL_CLIENT_ID = "f9ba8736-f7fa-4553-a305-5b187f0c4152"
CANDIDATE_EXTERNAL_SCOPE = "access_as_user"

CANDIDATE_EXTERNAL_ISSUER = (
    "https://c8573333-aad0-4a28-8e40-c20e17989f61.ciamlogin.com/"
    "c8573333-aad0-4a28-8e40-c20e17989f61/v2.0"
)

CANDIDATE_EXTERNAL_JWKS_URL = (
    "https://tbbdexternal.ciamlogin.com/"
    "c8573333-aad0-4a28-8e40-c20e17989f61/"
    "discovery/v2.0/keys"
    "?appid=f9ba8736-f7fa-4553-a305-5b187f0c4152"
)

CANDIDATE_EXTERNAL_AUDIENCES = [
    CANDIDATE_EXTERNAL_CLIENT_ID,
    f"api://{CANDIDATE_EXTERNAL_CLIENT_ID}",
]

EMAIL_CLAIM_TYPES = {
    "preferred_username",
    "email",
    "upn",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn",
}


def _get_claim_values(claims: Any, claim_type: str) -> list[str]:
    """Extract unique, non-empty values for a claim type.

    Supports short and URI-qualified Easy Auth claim names.
    """
    if not isinstance(claims, list):
        return []

    aliases = {
        "roles": {"role", "roles"},
        "groups": {"group", "groups"},
        "tenantid": {"tid", "tenantid"},
        "objectidentifier": {"oid", "objectidentifier"},
    }

    target_types = aliases.get(
        claim_type.lower(),
        {claim_type.lower()},
    )

    values = []
    seen = set()

    for claim in claims:
        if not isinstance(claim, dict):
            continue

        normalized_type = str(claim.get("typ", "")).strip().lower()
        normalized_type = normalized_type.rsplit("/", 1)[-1]
        normalized_type = normalized_type.rsplit(":", 1)[-1]

        if normalized_type not in target_types:
            continue

        value = claim.get("val")
        if value is None:
            continue

        value = str(value).strip()
        if value and value not in seen:
            values.append(value)
            seen.add(value)

    return values


def _merge_claim_values(
    existing_values: Any,
    claim_values: list[str],
) -> list[str]:
    """Merge existing values with authenticated claims without duplicates."""
    if isinstance(existing_values, str):
        existing_values = [existing_values]

    if not isinstance(existing_values, (list, tuple, set)):
        existing_values = []

    result = []
    seen = set()

    for value in [*existing_values, *claim_values]:
        if not isinstance(value, str):
            continue

        value = value.strip()
        if value and value not in seen:
            result.append(value)
            seen.add(value)

    return result


def _get_easy_auth_principal(request: Request) -> Optional[dict]:
    principal_id = request.headers.get("X-MS-CLIENT-PRINCIPAL-ID")
    encoded_principal = request.headers.get("X-MS-CLIENT-PRINCIPAL")

    if not principal_id or not encoded_principal:
        return None

    try:
        padding = "=" * (-len(encoded_principal) % 4)
        decoded = base64.b64decode(
            encoded_principal + padding,
            validate=True,
        ).decode("utf-8")
        principal = json.loads(decoded)
    except (
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ):
        return None

    if not isinstance(principal, dict):
        return None

    principal["id"] = principal_id
    claims = principal.get("claims", [])

    if not isinstance(claims, list):
        claims = []

    principal["claims"] = claims

    # Easy Auth commonly provides roles and groups inside "claims".
    # Normalize them for authorization code that reads top-level fields.
    principal["roles"] = _merge_claim_values(
        principal.get("roles"),
        _get_claim_values(claims, "roles"),
    )
    principal["groups"] = _merge_claim_values(
        principal.get("groups"),
        _get_claim_values(claims, "groups"),
    )

    # Normalize Entra External ID claims for employer identity validation.
    tenant_values = _get_claim_values(claims, "tenantid")
    object_values = _get_claim_values(claims, "objectidentifier")
    audience_values = _get_claim_values(claims, "aud")

    if tenant_values:
        principal["tenant_id"] = (
            principal.get("tenant_id") or tenant_values[0]
        )

    if object_values:
        principal["object_id"] = (
            principal.get("object_id") or object_values[0]
        )

    principal["audiences"] = _merge_claim_values(
        principal.get("audiences"),
        audience_values,
    )

    email_claim = next(
        (
            str(claim.get("val")).strip()
            for claim in claims
            if isinstance(claim, dict)
            and str(claim.get("typ", "")).lower() in EMAIL_CLAIM_TYPES
            and claim.get("val")
            and "@" in str(claim.get("val"))
        ),
        "",
    )

    header_name = request.headers.get(
        "X-MS-CLIENT-PRINCIPAL-NAME", ""
    ).strip()

    principal["email"] = email_claim or (
        header_name if "@" in header_name else ""
    )

    name_claim = next(
        (
            str(claim.get("val")).strip()
            for claim in claims
            if isinstance(claim, dict)
            and str(claim.get("typ", "")).lower() == "name"
            and claim.get("val")
        ),
        "",
    )

    if name_claim:
        principal["name"] = name_claim

    return principal


def _get_bearer_token(request: Request) -> Optional[str]:
    authorization = request.headers.get("Authorization", "")
    scheme, separator, credentials = authorization.partition(" ")

    if not separator or scheme.lower() != "bearer":
        return None

    token = credentials.strip()
    return token or None


def _get_entra_principal(request: Request) -> Optional[dict]:
    token = _get_bearer_token(request)

    if not token:
        return None

    try:
        signing_key = jwt.PyJWKClient(
            ENTRA_JWKS_URL
        ).get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=TBBD_CLIENT_ID,
            issuer=ENTRA_ISSUER,
        )
    except (
        jwt.PyJWTError,
        requests.RequestException,
        ValueError,
    ):
        return None

    # Explicitly restrict workforce tokens to Tenant 1.
    if str(claims.get("tid") or "").strip().lower() != (
        TBBD_TENANT_ID.lower()
    ):
        return None

    principal_id = claims.get("oid")

    if not isinstance(principal_id, str) or not principal_id.strip():
        return None

    raw_groups = claims.get("groups", [])
    raw_roles = claims.get("roles", [])

    groups = (
        [value for value in raw_groups if isinstance(value, str) and value]
        if isinstance(raw_groups, list)
        else []
    )
    roles = (
        [value for value in raw_roles if isinstance(value, str) and value]
        if isinstance(raw_roles, list)
        else []
    )

    email = (
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("upn")
        or ""
    )

    if not isinstance(email, str):
        email = ""

    name = claims.get("name")

    principal_claims = [
        {"typ": "groups", "val": group_id}
        for group_id in groups
    ]
    principal_claims.extend(
        {"typ": "roles", "val": role}
        for role in roles
    )
    principal_claims.extend(
        [
            {"typ": "oid", "val": principal_id},
            {"typ": "tid", "val": claims.get("tid", "")},
        ]
    )

    delegated_scopes = claims.get("scp")
    if isinstance(delegated_scopes, str) and delegated_scopes.strip():
        principal_claims.append(
            {"typ": "scp", "val": delegated_scopes}
        )

    principal = {
        "id": principal_id,
        "tenant_id": claims.get("tid"),
        "email": email,
        "groups": groups,
        "roles": roles,
        "claims": principal_claims,
    }

    if isinstance(name, str) and name.strip():
        principal["name"] = name.strip()

    return principal


def _get_candidate_external_id_principal(
    request: Request,
) -> Optional[dict]:
    """Validate a scoped access token issued by the TBBD External ID tenant."""
    token = _get_bearer_token(request)

    if not token:
        return None

    # The unverified issuer is used only to select the fixed candidate
    # validator. Signature, issuer and audience are verified below.
    try:
        unverified_claims = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_aud": False,
                "verify_iss": False,
            },
        )
    except jwt.PyJWTError:
        return None

    if unverified_claims.get("iss") != CANDIDATE_EXTERNAL_ISSUER:
        return None

    try:
        signing_key = jwt.PyJWKClient(
            CANDIDATE_EXTERNAL_JWKS_URL
        ).get_signing_key_from_jwt(token)

        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=CANDIDATE_EXTERNAL_AUDIENCES,
            issuer=CANDIDATE_EXTERNAL_ISSUER,
        )
    except (
        jwt.PyJWTError,
        requests.RequestException,
        ValueError,
    ):
        return None

    scopes = claims.get("scp", "")
    if (
        not isinstance(scopes, str)
        or CANDIDATE_EXTERNAL_SCOPE not in scopes.split()
    ):
        return None

    principal_id = claims.get("oid") or claims.get("sub")
    if not isinstance(principal_id, str) or not principal_id.strip():
        return None

    email = (
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("upn")
        or ""
    )

    if not email:
        emails = claims.get("emails")
        if isinstance(emails, list) and emails:
            email = emails[0]

    if not isinstance(email, str):
        email = ""

    roles = ["Candidate"]
    principal_claims = [
        {"typ": "roles", "val": "Candidate"},
        {"typ": "tid", "val": CANDIDATE_EXTERNAL_TENANT_ID},
    ]

    if claims.get("oid"):
        principal_claims.append(
            {"typ": "oid", "val": str(claims["oid"])}
        )
    else:
        principal_claims.append(
            {"typ": "sub", "val": principal_id}
        )

    audience_claim = claims.get("aud")
    if isinstance(audience_claim, str):
        audiences = [audience_claim]
    elif isinstance(audience_claim, list):
        audiences = [
            value for value in audience_claim
            if isinstance(value, str) and value.strip()
        ]
    else:
        audiences = []

    group_claim = claims.get("groups")
    if isinstance(group_claim, str):
        groups = [group_claim]
    elif isinstance(group_claim, list):
        groups = [
            value for value in group_claim
            if isinstance(value, str) and value.strip()
        ]
    else:
        groups = []

    for group_id in groups:
        principal_claims.append({"typ": "groups", "val": group_id})

    principal = {
        "id": principal_id,
        "email": email,
        "tenant_id": claims.get("tid"),
        "audiences": audiences,
        "groups": groups,
        "roles": roles,
        "claims": principal_claims,
        "identity_provider": "candidate_external_id",
    }

    name = claims.get("name")
    if isinstance(name, str) and name.strip():
        principal["name"] = name.strip()

    return principal



def is_employer_external_principal(principal: Optional[dict]) -> bool:
    """Validate the configured Employer External ID tenant and application."""
    if not isinstance(principal, dict):
        return False

    if str(principal.get("tenant_id") or "").lower() != (
        TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID.lower()
    ):
        return False

    if not str(principal.get("object_id") or "").strip():
        return False

    audiences = principal.get("audiences") or []
    if isinstance(audiences, str):
        audiences = [audiences]

    return (
        isinstance(audiences, (list, tuple, set))
        and TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID
        in {str(value) for value in audiences}
    )


TBBD_EXTERNAL_EMPLOYER_MANAGERS_GROUP_ID = (
    "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"
)


def has_external_employer_manager_group(
    principal: Optional[dict],
) -> bool:
    """Require Employer Manager group membership for Employer External ID."""
    if not is_employer_external_principal(principal):
        return False

    groups = principal.get("groups") or []
    if isinstance(groups, str):
        groups = [groups]

    if not isinstance(groups, (list, tuple, set)):
        groups = []

    group_ids = {str(value).strip().lower() for value in groups}

    claims = principal.get("claims") or []
    if isinstance(claims, list):
        group_ids.update(
            str(claim.get("val")).strip().lower()
            for claim in claims
            if isinstance(claim, dict)
            and str(claim.get("typ", "")).lower() == "groups"
            and claim.get("val")
        )

    return (
        TBBD_EXTERNAL_EMPLOYER_MANAGERS_GROUP_ID.lower()
        in group_ids
    )



def get_request_principal(request: Request) -> Optional[dict]:
    """
    Resolve the authenticated identity without mixing authentication sessions.

    A supplied Authorization header is authoritative:
    - Candidate External ID tokens use the dedicated candidate validator.
    - Workforce tokens use the workforce Entra validator.
    - Invalid or unsupported bearer tokens are rejected.
    - A supplied Authorization header never falls back to Easy Auth.

    Easy Auth is used only when no Authorization header is supplied.
    """
    authorization = request.headers.get("Authorization")

    if authorization is not None:
        scheme, separator, token = authorization.partition(" ")

        if (
            scheme.lower() != "bearer"
            or not separator
            or not token.strip()
        ):
            return None

        candidate_principal = _get_candidate_external_id_principal(request)
        if candidate_principal is not None:
            return candidate_principal

        return _get_entra_principal(request)

    return _get_easy_auth_principal(request)
