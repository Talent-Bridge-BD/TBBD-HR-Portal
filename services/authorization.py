from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class AuthorizationContext:
    user_id: str
    roles: frozenset[str]
    organization_ids: frozenset[str]
    is_global_administrator: bool


# Only verified, currently valid group mappings belong here.
# Employer Manager maps to the verified Tenant 2 group.
AUTHORIZATION_GROUPS = {
    "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
    "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
    "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
    "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
}

AUTHORIZATION_ROLES = frozenset({
    "Administrator",
    "HR Manager",
    "Employer Manager",
    "Employer",
    "Employee",
    "Candidate",
})


def normalize_role(role):
    """Normalize supported aliases while preserving unknown role names."""
    if role is None:
        return ""

    value = str(role).strip()
    if not value:
        return ""

    aliases = {
        "hr.manager": "HR Manager",
        "employer.manager": "Employer Manager",
        "employer": "Employer",
    }
    return aliases.get(value.casefold(), value)


def has_role(context: AuthorizationContext, role: str) -> bool:
    return normalize_role(role) in context.roles


def is_global_administrator(context: AuthorizationContext) -> bool:
    return context.is_global_administrator


def has_any_role(
    context: AuthorizationContext,
    roles: Iterable[str],
) -> bool:
    return bool(
        context.roles.intersection(
            normalize_role(role) for role in roles
        )
    )


def has_organization_access(
    context: AuthorizationContext,
    organization_id: str,
) -> bool:
    if is_global_administrator(context):
        return True
    return organization_id in context.organization_ids


def require_role(context: AuthorizationContext, role: str) -> None:
    if not has_role(context, role):
        raise PermissionError(f"Required role: {role}")


def require_organization_access(
    context: AuthorizationContext,
    organization_id: str,
) -> None:
    if not has_organization_access(context, organization_id):
        raise PermissionError(
            f"User is not authorized for organization: {organization_id}"
        )


def build_authorization_context(
    user_id: str,
    roles: Iterable[str],
    memberships: Iterable[object],
) -> AuthorizationContext:
    """Build context from verified roles and matching active memberships."""

    normalized_roles = {
        normalized
        for role in roles
        if (normalized := normalize_role(role))
    }

    membership_records = tuple(memberships)
    requested_user_id = str(user_id).strip().casefold()

    active_memberships = tuple(
        membership
        for membership in membership_records
        if (
            str(getattr(membership, "user_id", "")).strip().casefold()
            == requested_user_id
            and str(getattr(membership, "status", "")).strip().casefold()
            == "active"
        )
    )

    # Active Employer and Employer Manager memberships are authoritative
    # application evidence of those organization-scoped roles.
    # Do not infer Administrator, HR Manager, or Candidate from memberships.
    for membership in active_memberships:
        membership_role = normalize_role(
            getattr(membership, "role", "")
        )
        if membership_role in {
            "Employee",
            "Employer",
            "Employer Manager",
        }:
            normalized_roles.add(membership_role)

    normalized_roles = frozenset(normalized_roles)

    organization_ids = {
        membership.organization_id
        for membership in active_memberships
        if (
            getattr(membership, "organization_id", None)
            and normalize_role(getattr(membership, "role", ""))
            in {
                "Employee",
                "HR Manager",
                "Employer Manager",
                "Employer",
            }
            and normalize_role(getattr(membership, "role", ""))
            in normalized_roles
        )
    }

    return AuthorizationContext(
        user_id=user_id,
        roles=normalized_roles,
        organization_ids=frozenset(organization_ids),
        is_global_administrator="Administrator" in normalized_roles,
    )


def build_authorization_context_from_principal(
    principal: dict,
    memberships: Iterable[object],
) -> AuthorizationContext:
    """Resolve roles and verified groups from normalized fields and claims."""
    if not isinstance(principal, dict):
        principal = {}

    user_id = principal.get("id") or ""

    def values(value):
        if value is None:
            return set()
        if isinstance(value, str):
            return {value.strip()} if value.strip() else set()
        if isinstance(value, (list, tuple, set, frozenset)):
            return {
                str(item).strip()
                for item in value
                if item is not None and str(item).strip()
            }
        return set()

    roles = values(principal.get("roles"))
    groups = values(principal.get("groups"))

    claims = principal.get("claims") or []
    if isinstance(claims, (list, tuple)):
        for claim in claims:
            if not isinstance(claim, dict):
                continue

            claim_type = str(claim.get("typ") or "").strip().casefold()
            claim_value = str(claim.get("val") or "").strip()
            if not claim_type or not claim_value:
                continue

            # Easy Auth may provide short names or namespaced claim URIs.
            normalized_type = claim_type.rsplit("/", 1)[-1].rsplit(":", 1)[-1]

            if normalized_type in {"role", "roles"}:
                roles.add(claim_value)
            elif normalized_type == "groups":
                groups.add(claim_value)

    for role_name, group_id in AUTHORIZATION_GROUPS.items():
        if group_id in groups:
            roles.add(role_name)

    return build_authorization_context(
        user_id=user_id,
        roles=roles,
        memberships=memberships,
    )
