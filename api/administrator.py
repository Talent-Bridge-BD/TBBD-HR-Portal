from fastapi import APIRouter, HTTPException, Request

from repositories.organization import SqlOrganizationRepository
from repositories.administrator_notifications import (
    AdministratorNotificationRepository,
)
from repositories.audit_logs import AuditLogRepository
from repositories.application_roles import application_role_repository
from repositories.user_profile import SqlUserProfileRepository
from repositories.administrator_notifications import (
    AdministratorNotificationRepository,
)
from repositories.audit_logs import AuditLogRepository
from services.authorization import (
    AUTHORIZATION_ROLES,
    build_authorization_context_from_principal,
    is_global_administrator,
)
from services.local_auth import get_request_principal


router = APIRouter(
    prefix="/api/administrator",
    tags=["administrator"],
)

_organization_repository = SqlOrganizationRepository()
_user_profile_repository = SqlUserProfileRepository()
_notification_repository = AdministratorNotificationRepository()
_audit_log_repository = AuditLogRepository()


def _get_administrator_context(request: Request):
    principal = get_request_principal(request)

    if not principal or not principal.get("id"):
        raise HTTPException(
            status_code=401,
            detail="Authenticated user required",
        )

    # First trust only roles and group mappings recognized by the central
    # authorization service.
    authorization_principal = dict(principal)
    context = build_authorization_context_from_principal(
        authorization_principal,
        [],
    )

    # Application-managed Administrator assignments are a separate,
    # explicit authorization source. Resolve the canonical application
    # user ID before checking that assignment.
    if not is_global_administrator(context):
        principal_email = str(principal.get("email") or "").strip()
        user_id = str(principal["id"])

        if principal_email:
            try:
                profile = _user_profile_repository.get_by_email(
                    principal_email
                )
            except ValueError:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Multiple user profiles match the signed-in email."
                    ),
                )

            if profile is not None:
                user_id = str(profile.user_id)

        try:
            has_application_admin_role = (
                application_role_repository.has_role(
                    user_id,
                    "Administrator",
                )
            )
        except Exception as ex:
            print(
                f"[ADMIN ROLE LOOKUP FAILED] {type(ex).__name__}: {ex}",
                flush=True,
            )
            has_application_admin_role = False

        if has_application_admin_role:
            authorization_principal["id"] = user_id
            roles = set(authorization_principal.get("roles") or [])
            roles.add("Administrator")
            authorization_principal["roles"] = list(roles)

            context = build_authorization_context_from_principal(
                authorization_principal,
                [],
            )

    if not is_global_administrator(context):
        raise HTTPException(
            status_code=403,
            detail="Administrator access required",
        )

    return context


@router.get("/dashboard")
def get_administrator_dashboard(request: Request):
    _get_administrator_context(request)

    organizations = _organization_repository.list_active_organizations()
    members = _organization_repository.list_all_members()
    notification_metrics = _notification_repository.get_dashboard_metrics(
        days=30
    )
    activity_metrics = _audit_log_repository.get_dashboard_metrics(
        days=30
    )

    notification_template_count = _notification_repository.count_templates()
    delivery_status_counts = (
        _notification_repository.get_delivery_status_counts(days=30)
    )
    activity_counts = _audit_log_repository.get_recent_activity_counts(
        days=30
    )

    return {
        "organizations": {
            "total": len(organizations),
            "active": sum(
                1
                for organization in organizations
                if organization.status == "active"
            ),
        },
        "users": {
            "total": len({member.user_id for member in members}),
            "active": len({
                member.user_id
                for member in members
                if member.status == "active"
            }),
        },
        "roles": {
            "total": len(AUTHORIZATION_ROLES),
            "permissionSets": None,
        },
        "notifications": {
            "templates": notification_template_count,
            "deliveryStatus": delivery_status_counts,
        },
        "system": {
            "settings": None,
            "integrations": None,
            "recentActions": activity_counts["recentActions"],
            "failedEvents": activity_counts["failedEvents"],
        },
        "reportingPeriodDays": 30,
    }
