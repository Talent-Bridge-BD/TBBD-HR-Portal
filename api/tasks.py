from datetime import datetime, timezone

import logging

import uuid



from fastapi import APIRouter, HTTPException, Request

from pydantic import BaseModel, Field, field_validator



from models.task import Task, TaskPriority, TaskStatus

from repositories.audit_logs import AuditLogRepository

from repositories.organization import SqlOrganizationRepository

from repositories.tasks import SqlTaskRepository
from repositories.user_profile import SqlUserProfileRepository

from repositories.external_identity import SqlExternalIdentityMappingRepository

from services.authorization import (

    AUTHORIZATION_GROUPS,

    build_authorization_context,

    is_global_administrator,

)

from services.identity_resolution import resolve_application_user_id

from services.local_auth import get_request_principal

from services.task_management import (

    task_to_dict,

    validate_status_transition,

    validate_task_creation,

)



logger = logging.getLogger(__name__)



router = APIRouter(prefix="/api/tasks", tags=["tasks"])



_task_repository = SqlTaskRepository()

_organization_repository = SqlOrganizationRepository()
_user_profile_repository = SqlUserProfileRepository()

_identity_mapping_repository = SqlExternalIdentityMappingRepository(

    _organization_repository._connection

)

_audit_log_repository = AuditLogRepository()





class TaskCreateRequest(BaseModel):

    organization_id: str = Field(min_length=1, max_length=36)

    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def title_must_contain_non_whitespace(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title must contain at least one non-whitespace character")
        return value

    description: str = Field(default="", max_length=10000)

    assigned_to_user_id: str = Field(min_length=1, max_length=100)

    priority: TaskPriority = TaskPriority.NORMAL

    due_at: datetime | None = None





class TaskStatusUpdateRequest(BaseModel):

    status: TaskStatus





def _claim_values(principal: dict, claim_type: str) -> set[str]:

    values = set()

    raw = principal.get(claim_type) or []

    if isinstance(raw, str):

        raw = [raw]

    values.update(str(value).strip() for value in raw if str(value).strip())



    claims = principal.get("claims") or []

    for claim in claims:

        if not isinstance(claim, dict):

            continue

        actual = str(claim.get("typ") or "").strip().casefold()

        actual = actual.rsplit("/", 1)[-1].rsplit(":", 1)[-1]

        if actual in ({claim_type.casefold(), "role"} if claim_type == "roles" else {claim_type.casefold()}):

            value = str(claim.get("val") or "").strip()

            if value:

                values.add(value)

    return values





def _get_authorization_context(request: Request):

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

    roles = set(_claim_values(principal, "roles"))

    groups = {value.casefold() for value in _claim_values(principal, "groups")}

    for role, group_id in AUTHORIZATION_GROUPS.items():

        if group_id.casefold() in groups:

            roles.add(role)



    memberships = _organization_repository.get_active_memberships(user_id)

    return build_authorization_context(

        user_id=user_id,

        roles=roles,

        memberships=memberships,

    )





def _active_employee_membership(user_id: str, organization_id: str) -> bool:

    memberships = _organization_repository.get_active_memberships(user_id)

    return any(

        str(getattr(item, "organization_id", "")).casefold() == organization_id.casefold()

        and str(getattr(item, "user_id", "")).casefold() == user_id.casefold()

        and str(getattr(item, "status", "")).casefold() == "active"

        and str(getattr(item, "role", "")).casefold() == "employee"

        for item in memberships

    )







def _employee_organization_ids(context) -> set[str]:
    """Return only organizations with an active Employee membership."""
    memberships = _organization_repository.get_active_memberships(context.user_id)
    return {
        str(getattr(item, "organization_id", ""))
        for item in memberships
        if (
            str(getattr(item, "user_id", "")).casefold() == context.user_id.casefold()
            and str(getattr(item, "status", "")).casefold() == "active"
            and str(getattr(item, "role", "")).casefold() == "employee"
            and getattr(item, "organization_id", None)
        )
    }


def _hr_manager_organization_ids(context) -> set[str]:

    """Return only organizations with an active HR Manager membership."""

    memberships = _organization_repository.get_active_memberships(context.user_id)

    return {

        str(getattr(item, "organization_id", ""))

        for item in memberships

        if (

            str(getattr(item, "user_id", "")).casefold() == context.user_id.casefold()

            and str(getattr(item, "status", "")).casefold() == "active"

            and str(getattr(item, "role", "")).casefold() == "hr manager"

            and getattr(item, "organization_id", None)

        )

    }



def _utc_naive(value: datetime | None) -> datetime | None:

    if value is None:

        return None

    if value.tzinfo is None:

        return value

    return value.astimezone(timezone.utc).replace(tzinfo=None)





def _audit(context, request: Request, action: str, task: Task, details: dict):
    try:
        principal = get_request_principal(request) or {}
        _audit_log_repository.create_log(
            user_id=context.user_id,
            user_email=principal.get("email"),
            user_name=principal.get("name"),
            organization_id=task.organization_id,
            event_type="employee_task",
            action=action,
            entity_type="employee_task",
            entity_id=task.id,
            status="success",
            details=details,
        )
    except Exception as exc:
        # Task persistence has already committed in a separate transaction.
        logger.exception("Task audit log write failed for task_id=%s", task.id)
        if action == "create":
            detail = (
                "Task was created, but audit logging failed. "
                "Do not retry task creation; verify the task before retrying."
            )
        elif action == "status_update":
            detail = (
                "Task status was updated, but audit logging failed. "
                "Do not retry the status update; verify the task before retrying."
            )
        else:
            detail = (
                "Task operation was applied, but audit logging failed. "
                "Do not retry; verify the task before retrying."
            )
        raise HTTPException(status_code=500, detail=detail) from exc


def _visible_task_or_404(task_id: str, context) -> Task:

    task = _task_repository.get(task_id)

    if task is None:

        raise HTTPException(status_code=404, detail="Task not found")



    manager_scope = (

        "HR Manager" in context.roles

        and task.organization_id.casefold()

        in {value.casefold() for value in _hr_manager_organization_ids(context)}

    )

    if is_global_administrator(context):
        active_organization_ids = {
            str(getattr(item, "id", "")).casefold()
            for item in _organization_repository.list_active_organizations()
            if getattr(item, "id", None)
        }
        if task.organization_id.casefold() in active_organization_ids:
            return task
        raise HTTPException(status_code=404, detail="Task not found")

    if manager_scope:
        return task



    if (

        "Employee" in context.roles

        and task.assigned_to_user_id.casefold() == context.user_id.casefold()
        and _active_employee_membership(context.user_id, task.organization_id)

    ):

        return task



    # Hide existence of another user's or another organization's task.

    raise HTTPException(status_code=404, detail="Task not found")





@router.get("")

def list_tasks(request: Request):

    context = _get_authorization_context(request)



    if is_global_administrator(context) or "HR Manager" in context.roles:

        if is_global_administrator(context):

            organizations = _organization_repository.list_active_organizations()

            organization_ids = {

                str(getattr(item, "id", ""))

                for item in organizations

                if getattr(item, "id", None)

            }

        else:

            organization_ids = _hr_manager_organization_ids(context)

        return [

            task_to_dict(task)

            for task in _task_repository.list_for_organizations(organization_ids)

        ]



    if "Employee" in context.roles:

        employee_organization_ids = {

            value.casefold() for value in _employee_organization_ids(context)

        }

        return [

            task_to_dict(task)

            for task in _task_repository.list_for_assignee(context.user_id)

            if task.organization_id.casefold() in employee_organization_ids

        ]



    raise HTTPException(status_code=403, detail="Staff task access is required")





@router.get("/assignees")
def list_task_assignees(organization_id: str, request: Request):
    """Return the minimum employee identity data needed for task assignment."""
    context = _get_authorization_context(request)
    try:
        organization_id = str(uuid.UUID(organization_id.strip()))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="organization_id must be a valid UUID")

    if is_global_administrator(context):
        active_ids = {
            str(getattr(item, "id", "")).casefold()
            for item in _organization_repository.list_active_organizations()
            if getattr(item, "id", None)
        }
        if organization_id.casefold() not in active_ids:
            raise HTTPException(status_code=404, detail="Organization not found")
    elif organization_id.casefold() not in {
        value.casefold() for value in _hr_manager_organization_ids(context)
    }:
        raise HTTPException(status_code=403, detail="User is not authorized for this organization")

    members = _organization_repository.list_members(organization_id)
    user_ids = [
        str(item.user_id)
        for item in members
        if str(getattr(item, "status", "")).casefold() == "active"
        and str(getattr(item, "role", "")).casefold() == "employee"
        and getattr(item, "user_id", None)
    ]

    profiles = {}
    if user_ids:
        try:
            profiles = _user_profile_repository.get_profiles(user_ids)
        except Exception:
            logger.exception("Unable to load task assignee profile names")

    result = []
    for user_id in user_ids:
        profile = profiles.get(user_id)
        full_name = str(getattr(profile, "full_name", "") or "").strip()
        result.append({
            "user_id": user_id,
            "display_name": full_name or user_id,
        })

    return result


@router.get("/{task_id}")

def get_task(task_id: str, request: Request):

    context = _get_authorization_context(request)

    task = _visible_task_or_404(task_id, context)

    return task_to_dict(task)





@router.post("", status_code=201)

def create_task(payload: TaskCreateRequest, request: Request):

    context = _get_authorization_context(request)



    if not (

        is_global_administrator(context)

        or "HR Manager" in context.roles

    ):

        raise HTTPException(

            status_code=403,

            detail="HR Manager or Administrator role is required",

        )



    organization_id = payload.organization_id.strip()

    try:

        organization_id = str(uuid.UUID(organization_id))

    except (ValueError, TypeError, AttributeError):

        raise HTTPException(status_code=400, detail="organization_id must be a valid UUID")



    if is_global_administrator(context):

        active_organization_ids = {

            str(getattr(item, "id", ""))

            for item in _organization_repository.list_active_organizations()

            if getattr(item, "id", None)

        }

        if organization_id.casefold() not in {value.casefold() for value in active_organization_ids}:

            raise HTTPException(status_code=400, detail="Organization must exist and be active")

    elif organization_id.casefold() not in {

        value.casefold() for value in _hr_manager_organization_ids(context)

    }:

        raise HTTPException(status_code=403, detail="User is not authorized for this organization")



    assignee_id = payload.assigned_to_user_id.strip()

    if not _active_employee_membership(assignee_id, organization_id):

        raise HTTPException(

            status_code=400,

            detail="Assignee must have an active Employee membership in this organization",

        )



    title = payload.title.strip()

    try:

        validate_task_creation(

            organization_id=organization_id,

            title=title,

            assigned_to_user_id=assignee_id,

            assigned_by_user_id=context.user_id,

        )

    except ValueError as exc:

        raise HTTPException(status_code=400, detail=str(exc))



    now = datetime.now(timezone.utc).replace(tzinfo=None)

    task = Task(

        id=str(uuid.uuid4()),

        organization_id=organization_id,

        title=title,

        description=payload.description.strip(),

        assigned_to_user_id=assignee_id,

        assigned_by_user_id=context.user_id,

        status=TaskStatus.PENDING,

        priority=payload.priority,

        due_at=_utc_naive(payload.due_at),

        created_at=now,

        updated_at=now,

    )

    created = _task_repository.create(task)

    _audit(context, request, "create", created, {

        "assigned_to_user_id": created.assigned_to_user_id,

        "priority": created.priority.value,

        "due_at": created.due_at.isoformat() if created.due_at else None,

    })

    return task_to_dict(created)





@router.patch("/{task_id}/status")

def update_task_status(

    task_id: str,

    payload: TaskStatusUpdateRequest,

    request: Request,

):

    context = _get_authorization_context(request)

    task = _visible_task_or_404(task_id, context)



    # Only the assigned employee may change task status. Managers can inspect,

    # but cannot impersonate an employee's completion action.

    if task.assigned_to_user_id.casefold() != context.user_id.casefold() or "Employee" not in context.roles:

        raise HTTPException(status_code=404, detail="Task not found")



    try:

        validate_status_transition(task.status, payload.status)

    except ValueError as exc:

        raise HTTPException(status_code=400, detail=str(exc))



    now = datetime.now(timezone.utc).replace(tzinfo=None)

    completed_at = now if payload.status == TaskStatus.COMPLETED else None

    updated = _task_repository.update_status(

        task_id, task.status, payload.status, now, completed_at

    )

    if updated is None:

        raise HTTPException(status_code=404, detail="Task not found")



    _audit(context, request, "status_update", updated, {

        "previous_status": task.status.value,

        "new_status": updated.status.value,

    })

    return task_to_dict(updated)
