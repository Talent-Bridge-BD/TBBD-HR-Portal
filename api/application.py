
from fastapi import APIRouter, HTTPException, Request

from repositories.application import SqlApplicationRepository
from repositories.application_roles import application_role_repository
from repositories.user_profile import SqlUserProfileRepository
from repositories.audit_logs import AuditLogRepository
from repositories.candidate_document import SqlCandidateDocumentRepository
from repositories.blob_storage import BlobStorageRepository
from repositories.organization import SqlOrganizationRepository
from services.application import ApplicationService
from services.authorization import (
    build_authorization_context_from_principal,
    is_global_administrator,
)
from services.local_auth import get_request_principal
from services.employer_identity import resolve_employer_principal


router = APIRouter(
    prefix="/api/applications",
    tags=["applications"],
)

_application_repository = SqlApplicationRepository()
_application_service = ApplicationService(
    _application_repository,
)
_organization_repository = SqlOrganizationRepository()
_user_profile_repository = SqlUserProfileRepository()
_candidate_document_repository = SqlCandidateDocumentRepository()
_blob_repository = BlobStorageRepository()
_audit_log_repository = AuditLogRepository()


def get_application_authorization_context(
    request: Request,
):
    principal = get_request_principal(request)
    principal = resolve_employer_principal(principal)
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

    authorization_principal = dict(principal)
    context = build_authorization_context_from_principal(
        authorization_principal,
        [],
    )

    # Application-managed Administrator assignments are a separate,
    # explicit authorization source. Resolve the canonical application
    # user ID before checking the assignment.
    if not is_global_administrator(context):
        principal_email = str(principal.get("email") or "").strip()
        application_user_id = str(principal_id)
        ambiguous_email = False

        if principal_email and not authorization_principal.get("_employer_external_identity_resolved"):
            try:
                profile = _user_profile_repository.get_by_email(
                    principal_email
                )
            except ValueError:
                profile = None
                ambiguous_email = True

            if profile is not None:
                application_user_id = str(profile.user_id)

        try:
            has_application_admin_role = (
                not ambiguous_email
                and application_role_repository.has_role(
                    application_user_id,
                    "Administrator",
                )
            )
        except Exception as ex:
            print(
                f"[APPLICATION ADMIN ROLE LOOKUP FAILED] "
                f"{type(ex).__name__}: {ex}",
                flush=True,
            )
            has_application_admin_role = False

        if has_application_admin_role:
            authorization_principal["id"] = application_user_id
            roles = set(authorization_principal.get("roles") or [])
            roles.add("Administrator")
            authorization_principal["roles"] = list(roles)

            context = build_authorization_context_from_principal(
                authorization_principal,
                [],
            )

    memberships = _organization_repository.get_active_memberships(
        context.user_id,
    )
    context = build_authorization_context_from_principal(
        authorization_principal,
        memberships,
    )

    allowed_roles = {
        "Employer Manager",
        "HR Manager",
        "Administrator",
    }
    if not context.roles.intersection(allowed_roles):
        raise HTTPException(
            status_code=403,
            detail="Employer management role is required",
        )

    return context


def _require_organization_access(

    request: Request,
    organization_id: str,
):
    context = get_application_authorization_context(request)

    if is_global_administrator(context):
        return context

    if organization_id not in context.organization_ids:
        raise HTTPException(
            status_code=403,
            detail="User is not authorized for this organization",
        )

    return context


@router.get("")
async def list_applications(
    request: Request,
    organization_id: str | None = None,
):
    context = get_application_authorization_context(request)

    if is_global_administrator(context) and not organization_id:
        applications = _application_service.list_all_active_organization_applications()
    else:
        if not organization_id:
            raise HTTPException(
                status_code=400,
                detail="organization_id is required",
            )

        _require_organization_access(
            request,
            organization_id,
        )

        applications = _application_service.list_applications(
            organization_id,
        )

    return {
        "applications": [
            item.__dict__
            for item in applications
        ]
    }


@router.put("/{application_id}/status")
async def update_application_status(
    application_id: str,
    organization_id: str,
    status: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
    )
    principal = get_request_principal(request) or {}

    allowed_statuses = {
        "submitted",
        "under_review",
        "shortlisted",
        "interview",
        "offered",
        "hired",
        "rejected",
        "withdrawn",
    }

    normalized_status = status.strip().lower()

    if normalized_status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid application status: {status}",
        )

    existing_application = _application_service.get_application(
        organization_id,
        application_id,
    )

    if existing_application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found",
        )

    previous_status = existing_application.status

    application = _application_service.update_status(
        organization_id,
        application_id,
        normalized_status,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found",
        )

    _audit_log_repository.create_log(
        user_id=principal.get("id"),
        user_email=principal.get("email"),
        user_name=principal.get("name"),
        organization_id=organization_id,
        event_type="application",
        action="status_update",
        entity_type="application",
        entity_id=str(application.id),
        status="success",
        details={
            "candidate_id": application.candidate_id,
            "candidate_email": application.candidate_email,
            "job_id": application.job_id,
            "job_title": application.job_title,
            "previous_status": previous_status,
            "new_status": application.status,
        },
    )

    return {
        "application": application.__dict__,
        "message": "Application status updated successfully",
    }


@router.get("/{application_id}/documents")
async def list_application_documents(
    application_id: str,
    organization_id: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
    )

    application = _application_service.get_application(
        organization_id,
        application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found",
        )

    documents = _candidate_document_repository.list_documents_for_application(
        organization_id,
        application_id,
    )

    return {
        "documents": [document.__dict__ for document in documents],
    }

@router.get("/{application_id}/documents/{document_id}")
async def view_application_document(
    application_id: str,
    document_id: str,
    organization_id: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
    )

    application = _application_service.get_application(
        organization_id,
        application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found",
        )

    document = _candidate_document_repository.get_document(
        application.candidate_id,
        document_id,
    )

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    try:
        file_bytes = _blob_repository.download(document.blob_name)
    except Exception:
        raise HTTPException(
            status_code=404,
            detail="Document file could not be retrieved",
        )

    from fastapi.responses import Response

    return Response(
        content=file_bytes,
        media_type=document.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": (
                f'inline; filename="{document.file_name}"'
            )
        },
    )


@router.get("/{application_id}")
async def get_application(
    application_id: str,
    organization_id: str,
    request: Request,
):
    _require_organization_access(
        request,
        organization_id,
    )

    application = _application_service.get_application(
        organization_id,
        application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="Application not found",
        )

    return {
        "application": application.__dict__
    }
