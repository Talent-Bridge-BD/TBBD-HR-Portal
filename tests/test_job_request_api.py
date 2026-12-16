from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.job_request as job_request_api
from main import app
from models.job_request import JobRequest
from models.organization import OrganizationMembership


ORGANIZATION_ID = "org-001"
OTHER_ORGANIZATION_ID = "org-002"
REQUEST_ID = "request-001"
USER_ID = "user-001"
OTHER_USER_ID = "user-002"


def make_membership(user_id, role, organization_id=ORGANIZATION_ID):
    return OrganizationMembership(
        id=f"membership-{user_id}-{role}",
        organization_id=organization_id,
        user_id=user_id,
        role=role,
        status="active",
    )


def make_request(
    request_id=REQUEST_ID,
    requested_by=USER_ID,
    status="pending",
    organization_id=ORGANIZATION_ID,
):
    return JobRequest(
        id=request_id,
        organization_id=organization_id,
        requested_by=requested_by,
        title="Test Position",
        description="Test description",
        employment_type="Full-time",
        location="Dhaka",
        country="Bangladesh",
        number_of_positions=2,
        working_hours="Full-time",
        benefits="Standard benefits",
        status=status,
        requested_at=datetime(2026, 12, 16),
    )


class FakeOrganizationRepository:
    def __init__(self, memberships):
        self.memberships = memberships

    def get_active_memberships(self, user_id):
        return [
            membership
            for membership in self.memberships
            if membership.user_id == user_id
        ]


class FakeJobRequestService:
    def __init__(self, requests=None):
        self.requests = {
            item.id: item for item in (requests or [])
        }

    def list_requests(self, organization_id):
        return [
            item
            for item in self.requests.values()
            if item.organization_id == organization_id
        ]

    def get_request(self, organization_id, request_id):
        item = self.requests.get(request_id)
        if item and item.organization_id == organization_id:
            return item
        return None

    def save_request(self, request):
        if not request.id:
            request = replace(request, id="request-created")
        self.requests[request.id] = request
        return request


class FakeAuditRepository:
    def __init__(self):
        self.entries = []

    def create_log(self, **kwargs):
        self.entries.append(kwargs)
        return "audit-test-id"


@pytest.fixture
def setup_api(monkeypatch):
    memberships = [
        make_membership(USER_ID, "Employer"),
        make_membership(OTHER_USER_ID, "Employer"),
        make_membership("manager-001", "Employer Manager"),
    ]

    organization_repository = FakeOrganizationRepository(memberships)
    request_service = FakeJobRequestService([
        make_request(),
        make_request(
            request_id="other-owner-request",
            requested_by=OTHER_USER_ID,
        ),
        make_request(
            request_id="approved-request",
            status="approved",
        ),
    ])
    audit_repository = FakeAuditRepository()

    def fake_principal(request):
        user_id = request.headers.get("X-Test-User", USER_ID)
        groups = request.headers.get("X-Test-Groups", "")
        claims = [
            {"typ": "groups", "val": group.strip()}
            for group in groups.split(",")
            if group.strip()
        ]
        return {
            "id": user_id,
            "email": f"{user_id}@example.test",
            "name": "Test User",
            "claims": claims,
        }

    monkeypatch.setattr(
        job_request_api,
        "get_request_principal",
        fake_principal,
    )
    monkeypatch.setattr(
        job_request_api,
        "resolve_employer_principal",
        lambda principal: principal,
    )
    monkeypatch.setattr(
        job_request_api,
        "_organization_repository",
        organization_repository,
    )
    monkeypatch.setattr(
        job_request_api,
        "_job_request_service",
        request_service,
    )
    monkeypatch.setattr(
        job_request_api,
        "_audit_log_repository",
        audit_repository,
    )

    return {
        "client": TestClient(app),
        "service": request_service,
        "audit": audit_repository,
    }


def headers(user_id=USER_ID, groups=None):
    result = {"X-Test-User": user_id}
    if groups:
        result["X-Test-Groups"] = ",".join(groups)
    return result


def request_payload(title="Updated Position"):
    return {
        "organization_id": ORGANIZATION_ID,
        "title": title,
        "description": "Updated description",
        "employment_type": "Full-time",
        "location": "Dhaka",
        "country": "Bangladesh",
        "number_of_positions": 3,
        "working_hours": "Full-time",
        "benefits": "Standard benefits",
    }


def test_employer_can_list_own_organization_requests(setup_api):
    response = setup_api["client"].get(
        "/api/job-requests",
        params={"organization_id": ORGANIZATION_ID},
        headers=headers(),
    )

    assert response.status_code == 200
    assert len(response.json()["requests"]) == 3


def test_employer_cannot_list_another_organization(setup_api):
    response = setup_api["client"].get(
        "/api/job-requests",
        params={"organization_id": OTHER_ORGANIZATION_ID},
        headers=headers(),
    )

    assert response.status_code == 403


def test_employer_can_create_request_for_own_organization(setup_api):
    response = setup_api["client"].post(
        "/api/job-requests",
        json=request_payload("New Position"),
        headers=headers(),
    )

    assert response.status_code == 200
    created = response.json()["request"]
    assert created["id"] == "request-created"
    assert created["requested_by"] == USER_ID
    assert created["organization_id"] == ORGANIZATION_ID
    assert created["status"] == "pending"
    assert setup_api["audit"].entries[-1]["action"] == "create"


def test_employer_can_edit_own_pending_request(setup_api):
    response = setup_api["client"].put(
        f"/api/job-requests/{REQUEST_ID}",
        json=request_payload(),
        headers=headers(),
    )

    assert response.status_code == 200
    assert response.json()["request"]["title"] == "Updated Position"
    assert response.json()["request"]["requested_by"] == USER_ID


def test_employer_cannot_edit_another_users_request(setup_api):
    response = setup_api["client"].put(
        "/api/job-requests/other-owner-request",
        json=request_payload(),
        headers=headers(),
    )

    assert response.status_code == 403
    assert "only edit job requests you submitted" in response.json()["detail"]


def test_employer_manager_can_edit_another_users_pending_request(setup_api):
    response = setup_api["client"].put(
        "/api/job-requests/other-owner-request",
        json=request_payload("Manager Updated Position"),
        headers=headers("manager-001"),
    )

    assert response.status_code == 200
    assert (
        response.json()["request"]["title"]
        == "Manager Updated Position"
    )


def test_employer_cannot_approve_job_request(setup_api):
    response = setup_api["client"].post(
        f"/api/job-requests/{REQUEST_ID}/approve",
        params={"organization_id": ORGANIZATION_ID},
        headers=headers(),
    )

    assert response.status_code == 403
    assert (
        response.json()["detail"]
        == "HR Manager or Administrator role is required"
    )


def test_employer_cannot_edit_non_pending_request(setup_api):
    response = setup_api["client"].put(
        "/api/job-requests/approved-request",
        json=request_payload(),
        headers=headers(),
    )

    assert response.status_code == 409


def test_user_without_active_membership_cannot_access_requests(
    setup_api,
):
    response = setup_api["client"].get(
        "/api/job-requests",
        params={"organization_id": ORGANIZATION_ID},
        headers=headers("user-without-membership"),
    )

    assert response.status_code == 403
