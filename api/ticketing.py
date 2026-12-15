from datetime import datetime
import hashlib
import json
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel

from repositories.application import SqlApplicationRepository
from repositories.audit_logs import AuditLogRepository
from repositories.organization import SqlOrganizationRepository
from repositories.ticketing import (
    IdempotencyConflictError,
    SqlTicketingRepository,
)
from services.authorization import build_authorization_context, is_global_administrator
from services.local_auth import get_request_principal
from repositories.external_identity import SqlExternalIdentityMappingRepository
from services.identity_resolution import resolve_application_user_id
from services.ticketing import TicketingService


router = APIRouter(
    prefix="/api/ticketing",
    tags=["ticketing"],
)

_repository = SqlTicketingRepository()
_service = TicketingService(_repository)
_application_repository = SqlApplicationRepository()
_organization_repository = SqlOrganizationRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection
)
_audit_log_repository = AuditLogRepository()


def _claim_values(claims, claim_type: str) -> set[str]:
    values = set()

    for claim in claims or []:
        if not isinstance(claim, dict):
            continue

        if claim.get("typ") != claim_type:
            continue

        value = claim.get("val")
        if value:
            values.add(str(value).lower())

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
    claims = principal.get("claims", [])
    group_ids = _claim_values(claims, "groups")
    token_roles = _claim_values(claims, "roles")
    roles = set(token_roles)

    if "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1" in group_ids:
        roles.add("Employer Manager")
    if "9a977cf0-7c9f-4024-9415-357a8a4292bc" in group_ids:
        roles.add("HR Manager")
    if "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66" in group_ids:
        roles.add("Administrator")

    memberships = _organization_repository.get_active_memberships(user_id)
    return build_authorization_context(
        user_id=user_id,
        roles=roles,
        memberships=memberships,
    )


def _require_application_access(
    request: Request,
    application_id: str,
):
    context = _get_authorization_context(request)

    if is_global_administrator(context):
        application = _application_repository.get_application_by_id(
            application_id,
        )

        if application is None:
            raise HTTPException(
                status_code=404,
                detail="Application not found",
            )

        return context, application

    for organization_id in context.organization_ids:
        application = _application_repository.get_application(
            organization_id,
            application_id,
        )

        if application is not None:
            return context, application

    raise HTTPException(
        status_code=403,
        detail="You do not have access to this application",
    )


class TicketingCreateRequest(BaseModel):
    application_id: str

    airline_name: Optional[str] = None
    flight_number: Optional[str] = None
    booking_reference: Optional[str] = None
    ticket_number: Optional[str] = None

    departure_airport: Optional[str] = None
    arrival_airport: Optional[str] = None

    departure_datetime: Optional[datetime] = None
    arrival_datetime: Optional[datetime] = None


class TicketingUpdateRequest(BaseModel):
    airline_name: Optional[str] = None
    flight_number: Optional[str] = None
    booking_reference: Optional[str] = None
    ticket_number: Optional[str] = None

    departure_airport: Optional[str] = None
    arrival_airport: Optional[str] = None

    departure_datetime: Optional[datetime] = None
    arrival_datetime: Optional[datetime] = None

    status: str

    ticket_document_reference: Optional[str] = None
    notes: Optional[str] = None


@router.get("")
def list_ticketing(
    request: Request,
    application_id: str = Query(...),
):
    _require_application_access(request, application_id)
    return _service.list_by_application(application_id)


@router.post("")
def create_ticketing(
    request: TicketingCreateRequest,
    http_request: Request,
    idempotency_key: Optional[str] = Header(
        default=None,
        alias="Idempotency-Key",
    ),
):
    context, _ = _require_application_access(
        http_request,
        request.application_id,
    )
    principal = get_request_principal(http_request) or {}

    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()

        if not idempotency_key or len(idempotency_key) > 128:
            raise HTTPException(
                status_code=400,
                detail="Idempotency-Key must contain 1 to 128 characters",
            )

        principal = get_request_principal(http_request) or {}
        user_id = context.user_id

        canonical_payload = json.dumps(
            request.model_dump(),
            sort_keys=True,
            separators=(",", ":"),
            default=lambda value: (
                value.isoformat()
                if isinstance(value, datetime)
                else str(value)
            ),
        )
        request_hash = hashlib.sha256(
            canonical_payload.encode("utf-8")
        ).hexdigest()

        try:
            return _service.create_idempotent(
                user_id=user_id,
                user_email=principal.get("email"),
                user_name=principal.get("name"),
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                **request.model_dump(),
            )
        except IdempotencyConflictError as exc:
            raise HTTPException(
                status_code=409,
                detail=str(exc),
            )
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=str(exc),
            )

    try:
        ticketing = _service.create(
            application_id=request.application_id,
            airline_name=request.airline_name,
            flight_number=request.flight_number,
            booking_reference=request.booking_reference,
            ticket_number=request.ticket_number,
            departure_airport=request.departure_airport,
            arrival_airport=request.arrival_airport,
            departure_datetime=request.departure_datetime,
            arrival_datetime=request.arrival_datetime,
        )
        _audit_log_repository.create_log(
            user_id=context.user_id,
            user_email=principal.get("email"),
            user_name=principal.get("name"),
            organization_id=None,
            event_type="ticketing",
            action="create",
            entity_type="ticketing",
            entity_id=str(ticketing.id),
            status="success",
            details={
                "application_id": str(request.application_id),
            },
        )
        return ticketing
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )


@router.get("/{ticketing_id}")
def get_ticketing(
    ticketing_id: str,
    request: Request,
):
    ticketing = _service.get(ticketing_id)

    if ticketing is not None:
        _require_application_access(request, ticketing.application_id)

    if ticketing is None:
        raise HTTPException(
            status_code=404,
            detail="Ticketing record not found",
        )

    return ticketing


@router.put("/{ticketing_id}")
def update_ticketing(
    ticketing_id: str,
    request: TicketingUpdateRequest,
    http_request: Request,
):
    ticketing = _service.get(ticketing_id)

    if ticketing is None:
        raise HTTPException(
            status_code=404,
            detail="Ticketing record not found",
        )

    context, _ = _require_application_access(
        http_request,
        ticketing.application_id,
    )
    if not context.roles.intersection(
        {"Employer Manager", "HR Manager", "Administrator"}
    ):
        raise HTTPException(
            status_code=403,
            detail="Ticketing update role is required",
        )

    try:
        updated = _service.update(
            ticketing_id=ticketing_id,
            airline_name=request.airline_name,
            flight_number=request.flight_number,
            booking_reference=request.booking_reference,
            ticket_number=request.ticket_number,
            departure_airport=request.departure_airport,
            arrival_airport=request.arrival_airport,
            departure_datetime=request.departure_datetime,
            arrival_datetime=request.arrival_datetime,
            status=request.status,
            ticket_document_reference=request.ticket_document_reference,
            notes=request.notes,
        )

        tracked_fields = (
            "airline_name",
            "flight_number",
            "booking_reference",
            "ticket_number",
            "departure_airport",
            "arrival_airport",
            "departure_datetime",
            "arrival_datetime",
            "status",
            "ticket_document_reference",
            "notes",
        )

        changed_fields = [
            field
            for field in tracked_fields
            if getattr(ticketing, field, None)
            != getattr(updated, field, None)
        ]

        if changed_fields:
            principal = get_request_principal(http_request) or {}
            _audit_log_repository.create_log(
                user_id=context.user_id,
                user_email=principal.get("email"),
                user_name=principal.get("name"),
                organization_id=None,
                event_type="ticketing",
                action="update",
                entity_type="ticketing",
                entity_id=str(ticketing_id),
                status="success",
                details={
                    "application_id": str(ticketing.application_id),
                    "previous_status": getattr(ticketing, "status", None),
                    "new_status": getattr(updated, "status", None),
                    "changed_fields": changed_fields,
                },
            )

        return updated
    except ValueError as exc:
        if str(exc) == "Ticketing record not found":
            raise HTTPException(
                status_code=404,
                detail=str(exc),
            )

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        )
