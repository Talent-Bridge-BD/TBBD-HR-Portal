from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException

from main import app
from api import activity as api
from models.organization import OrganizationMembership


client = TestClient(app)


@pytest.fixture
def activity_api(monkeypatch):
    audit = Mock()
    organizations = Mock()
    principal = {
        "id": "activity-user-001",
        "roles": ["Administrator"],
        "groups": [],
        "claims": [],
    }

    organizations.get_active_memberships.return_value = []
    monkeypatch.setattr(api, "_audit_log_repository", audit)
    monkeypatch.setattr(api, "_organization_repository", organizations)
    monkeypatch.setattr(
        api,
        "get_request_principal",
        lambda request: principal,
    )

    return principal, audit, organizations


def test_administrator_receives_global_recent_activity(activity_api):
    principal, audit, organizations = activity_api
    expected = [{"id": "event-1"}, {"id": "event-2"}]
    audit.list_recent.return_value = expected

    response = client.get("/api/activity?limit=2")

    assert response.status_code == 200
    assert response.json() == {"activities": expected}
    audit.list_recent.assert_called_once_with(limit=2)
    audit.list_recent_for_organizations.assert_not_called()
    organizations.get_active_memberships.assert_called_once_with(
        principal["id"]
    )


def test_hr_manager_activity_is_scoped_to_active_organizations(activity_api):
    principal, audit, organizations = activity_api
    principal["roles"] = ["HR Manager"]
    organizations.get_active_memberships.return_value = [
        OrganizationMembership(
            id="membership-1",
            organization_id="org-allowed",
            user_id=principal["id"],
            role="HR Manager",
            status="active",
        ),
        OrganizationMembership(
            id="membership-2",
            organization_id="org-other-user",
            user_id="another-user",
            role="HR Manager",
            status="active",
        ),
        OrganizationMembership(
            id="membership-3",
            organization_id="org-inactive",
            user_id=principal["id"],
            role="HR Manager",
            status="inactive",
        ),
    ]
    expected = [{"id": "event-org"}]
    audit.list_recent_for_organizations.return_value = expected

    response = client.get("/api/activity?limit=4")

    assert response.status_code == 200
    assert response.json() == {"activities": expected}
    audit.list_recent.assert_not_called()
    audit.list_recent_for_organizations.assert_called_once_with(
        organization_ids=frozenset({"org-allowed"}),
        limit=4,
    )


@pytest.mark.parametrize("role", ["Candidate", "Employee", "Employer Manager"])
def test_non_authorized_roles_are_denied(activity_api, role):
    principal, audit, organizations = activity_api
    principal["roles"] = [role]

    response = client.get("/api/activity")

    assert response.status_code == 403
    audit.list_recent.assert_not_called()
    audit.list_recent_for_organizations.assert_not_called()


def test_missing_principal_is_unauthorized(activity_api, monkeypatch):
    _, audit, _ = activity_api
    monkeypatch.setattr(api, "get_request_principal", lambda request: None)

    response = client.get("/api/activity")

    assert response.status_code == 401
    audit.list_recent.assert_not_called()
    audit.list_recent_for_organizations.assert_not_called()
