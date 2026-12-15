import base64
import json
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.ticketing as ticketing_api
from models.ticketing import Ticketing


ORGANIZATION_ID = "005F50D3-26AB-F111-9B32-000D3AC9134A"
ADMINISTRATOR_GROUP_ID = "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"


def make_principal(
    principal_id,
    name,
    groups=None,
    roles=None,
):
    principal = {
        "claims": [
            {"typ": "name", "val": name},
            *[
                {"typ": "groups", "val": group}
                for group in (groups or [])
            ],
            *[
                {"typ": "roles", "val": role}
                for role in (roles or [])
            ],
        ]
    }

    return base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("utf-8")


def auth_headers():
    return {
        "X-MS-CLIENT-PRINCIPAL-ID": "user-001",
        "X-MS-CLIENT-PRINCIPAL-NAME": "administrator@example.test",
        "X-MS-CLIENT-PRINCIPAL": make_principal(
            "user-001",
            "Test Administrator",
            groups=[ADMINISTRATOR_GROUP_ID],
        ),
    }


def fake_organization_repository():
    return type(
        "FakeOrganizationRepository",
        (),
        {
            "get_active_memberships": lambda self, user_id: [
                type(
                    "Membership",
                    (),
                    {
                        "user_id": user_id,
                        "organization_id": ORGANIZATION_ID,
                        "status": "active",
                    },
                )()
            ]
        },
    )()


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(ticketing_api.router)

    ticketing_api._repository = MagicMock()
    ticketing_api._service = ticketing_api.TicketingService(
        ticketing_api._repository
    )

    application_repository = MagicMock()
    application_repository.get_application_by_id.return_value = type(
        "Application",
        (),
        {
            "id": "application-001",
            "organization_id": ORGANIZATION_ID,
        },
    )()

    monkeypatch.setattr(
        ticketing_api,
        "_application_repository",
        application_repository,
    )

    monkeypatch.setattr(
        ticketing_api,
        "_organization_repository",
        fake_organization_repository(),
    )

    monkeypatch.setattr(
        ticketing_api,
        "_audit_log_repository",
        MagicMock(),
    )

    return TestClient(app)


def sample_ticketing():
    return Ticketing(
        id="ticket-001",
        application_id="application-001",
        airline_name="Qatar Airways",
        flight_number="QR641",
        booking_reference="ABC123",
        ticket_number="1571234567890",
        departure_airport="DAC",
        arrival_airport="DOH",
        departure_datetime=datetime(2026, 10, 1, 10, 30),
        arrival_datetime=datetime(2026, 10, 1, 13, 45),
        status="Issued",
        ticket_document_reference="tickets/QR641.pdf",
        notes="Confirmed travel itinerary",
    )


def test_list_ticketing(client):
    ticket = sample_ticketing()
    ticketing_api._repository.list_by_application.return_value = [ticket]

    response = client.get(
        "/api/ticketing",
        params={"application_id": "application-001"},
        headers=auth_headers(),
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["application_id"] == "application-001"
    assert data[0]["airline_name"] == "Qatar Airways"
    assert data[0]["status"] == "Issued"


def test_create_ticketing(client):
    ticket = sample_ticketing()
    ticketing_api._repository.create.return_value = ticket

    response = client.post(
        "/api/ticketing",
        json={
            "application_id": "application-001",
            "airline_name": "Qatar Airways",
            "flight_number": "QR641",
            "booking_reference": "ABC123",
            "ticket_number": "1571234567890",
            "departure_airport": "DAC",
            "arrival_airport": "DOH",
            "departure_datetime": "2026-10-01T10:30:00",
            "arrival_datetime": "2026-10-01T13:45:00",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["airline_name"] == "Qatar Airways"
    assert data["flight_number"] == "QR641"
    assert data["status"] == "Issued"
    ticketing_api._repository.create.assert_called_once()


def test_get_ticketing(client):
    ticket = sample_ticketing()
    ticketing_api._repository.get.return_value = ticket

    response = client.get(
        "/api/ticketing/ticket-001",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "ticket-001"
    assert data["booking_reference"] == "ABC123"


def test_get_ticketing_not_found(client):
    ticketing_api._repository.get.return_value = None

    response = client.get(
        "/api/ticketing/missing-ticket",
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Ticketing record not found"


def test_update_ticketing(client):
    ticket = sample_ticketing()
    ticketing_api._repository.get.return_value = ticket
    ticketing_api._repository.update.return_value = ticket

    response = client.put(
        "/api/ticketing/ticket-001",
        json={
            "airline_name": "Qatar Airways",
            "flight_number": "QR641",
            "booking_reference": "ABC123",
            "ticket_number": "1571234567890",
            "departure_airport": "DAC",
            "arrival_airport": "DOH",
            "departure_datetime": "2026-10-01T10:30:00",
            "arrival_datetime": "2026-10-01T13:45:00",
            "status": "Issued",
            "ticket_document_reference": "tickets/QR641.pdf",
            "notes": "Confirmed travel itinerary",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "Issued"
    assert data["ticket_document_reference"] == "tickets/QR641.pdf"
    ticketing_api._repository.update.assert_called_once()


def test_update_ticketing_invalid_status(client):
    ticketing_api._repository.get.return_value = sample_ticketing()

    response = client.put(
        "/api/ticketing/ticket-001",
        json={
            "status": "Invalid Status",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 400
    assert "Invalid ticketing status" in response.json()["detail"]


def test_update_ticketing_not_found(client):
    ticketing_api._repository.get.return_value = sample_ticketing()
    ticketing_api._repository.update.side_effect = ValueError(
        "Ticketing record not found"
    )

    response = client.put(
        "/api/ticketing/missing-ticket",
        json={
            "status": "Completed",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Ticketing record not found"

def test_update_ticketing_unchanged_does_not_create_audit_log(client):
    ticket = sample_ticketing()

    ticketing_api._repository.get.return_value = ticket
    ticketing_api._repository.update.return_value = ticket

    response = client.put(
        "/api/ticketing/ticket-001",
        json={
            "airline_name": "Qatar Airways",
            "flight_number": "QR641",
            "booking_reference": "ABC123",
            "ticket_number": "1571234567890",
            "departure_airport": "DAC",
            "arrival_airport": "DOH",
            "departure_datetime": "2026-10-01T10:30:00",
            "arrival_datetime": "2026-10-01T13:45:00",
            "status": "Issued",
            "ticket_document_reference": "tickets/QR641.pdf",
            "notes": "Confirmed travel itinerary",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 200
    ticketing_api._audit_log_repository.create_log.assert_not_called()


def test_update_ticketing_changed_creates_one_audit_log(client):
    ticket = sample_ticketing()
    updated_ticket = sample_ticketing()
    updated_ticket.status = "Completed"

    ticketing_api._repository.get.return_value = ticket
    ticketing_api._repository.update.return_value = updated_ticket

    response = client.put(
        "/api/ticketing/ticket-001",
        json={
            "airline_name": "Qatar Airways",
            "flight_number": "QR641",
            "booking_reference": "ABC123",
            "ticket_number": "1571234567890",
            "departure_airport": "DAC",
            "arrival_airport": "DOH",
            "departure_datetime": "2026-10-01T10:30:00",
            "arrival_datetime": "2026-10-01T13:45:00",
            "status": "Completed",
            "ticket_document_reference": "tickets/QR641.pdf",
            "notes": "Confirmed travel itinerary",
        },
        headers=auth_headers(),
    )

    assert response.status_code == 200
    ticketing_api._audit_log_repository.create_log.assert_called_once()

    audit_details = (
        ticketing_api._audit_log_repository.create_log.call_args.kwargs["details"]
    )

    assert audit_details["previous_status"] == "Issued"
    assert audit_details["new_status"] == "Completed"
    assert audit_details["changed_fields"] == ["status"]

def _ticketing_create_payload():
    return {
        "application_id": "application-001",
        "airline_name": "Qatar Airways",
        "flight_number": "QR641",
        "booking_reference": "ABC123",
        "ticket_number": "1571234567890",
        "departure_airport": "DAC",
        "arrival_airport": "DOH",
        "departure_datetime": "2026-10-01T10:30:00",
        "arrival_datetime": "2026-10-01T13:45:00",
    }


def test_create_ticketing_with_idempotency_key_uses_atomic_repository_path(client):
    ticket = sample_ticketing()
    ticketing_api._repository.create_idempotent.return_value = ticket

    response = client.post(
        "/api/ticketing",
        json=_ticketing_create_payload(),
        headers={
            **auth_headers(),
            "Idempotency-Key": "ticket-create-operation-001",
        },
    )

    assert response.status_code == 200
    assert response.json()["id"] == "ticket-001"

    ticketing_api._repository.create_idempotent.assert_called_once()
    call_kwargs = (
        ticketing_api._repository.create_idempotent.call_args.kwargs
    )

    assert call_kwargs["user_id"] == "user-001"
    assert call_kwargs["idempotency_key"] == "ticket-create-operation-001"
    assert len(call_kwargs["request_hash"]) == 64
    assert call_kwargs["application_id"] == "application-001"

    # The repository writes the audit event in its own transaction.
    ticketing_api._audit_log_repository.create_log.assert_not_called()


def test_create_ticketing_idempotency_conflict_returns_409(client):
    ticketing_api._repository.create_idempotent.side_effect = (
        ticketing_api.IdempotencyConflictError(
            "Idempotency-Key was already used with a different request."
        )
    )

    response = client.post(
        "/api/ticketing",
        json=_ticketing_create_payload(),
        headers={
            **auth_headers(),
            "Idempotency-Key": "ticket-create-operation-002",
        },
    )

    assert response.status_code == 409
    assert "different request" in response.json()["detail"]
    ticketing_api._audit_log_repository.create_log.assert_not_called()


def test_create_ticketing_rejects_blank_idempotency_key(client):
    response = client.post(
        "/api/ticketing",
        json=_ticketing_create_payload(),
        headers={
            **auth_headers(),
            "Idempotency-Key": "   ",
        },
    )

    assert response.status_code == 400
    assert "Idempotency-Key" in response.json()["detail"]
    ticketing_api._repository.create_idempotent.assert_not_called()
    ticketing_api._repository.create.assert_not_called()
