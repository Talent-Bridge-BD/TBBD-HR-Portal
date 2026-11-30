from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from repositories.administrator_notifications import (
    AdministratorNotificationRepository,
)

from services.administrator_notifications import (
    AdministratorNotificationService,
)

from api.administrator import _get_administrator_context


router = APIRouter(
    prefix="/api/administrator/notifications",
    tags=["administrator notifications"],
)


_repository = AdministratorNotificationRepository()

_service = AdministratorNotificationService(
    _repository
)


def _require_administrator(request: Request):
    return _get_administrator_context(request)


class NotificationTemplateUpdateRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=500)
    html_body: str = Field(max_length=100000)


@router.get("/email-settings")
def get_email_settings(
    request: Request,
):

    _require_administrator(request)

    return _service.get_email_settings()


@router.get("/templates")
def list_templates(
    request: Request,
):

    _require_administrator(request)

    return _service.list_templates()


@router.get("/delivery-logs")
def list_delivery_logs(
    request: Request,
    limit: int = 100,
):

    _require_administrator(request)

    return _service.list_delivery_logs(
        limit=limit
    )


@router.put("/templates/{template_id}")
def update_template(
    template_id: str,
    payload: NotificationTemplateUpdateRequest,
    request: Request,
):
    _require_administrator(request)

    subject = payload.subject.strip()
    if not subject:
        raise HTTPException(
            status_code=422,
            detail="Subject cannot be blank",
        )

    updated_id = _service.update_template(
        template_id,
        subject,
        payload.html_body,
    )

    if updated_id is None:
        raise HTTPException(
            status_code=404,
            detail="Notification template not found",
        )

    return {"id": updated_id, "status": "updated"}