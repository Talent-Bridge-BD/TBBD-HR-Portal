from types import SimpleNamespace

from fastapi.testclient import TestClient

from main import app


client = TestClient(app)

ADMIN_GROUP_ID = "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"
HR_GROUP_ID = "9a977cf0-7c9f-4024-9415-357a8a4292bc"
EMPLOYER_GROUP_ID = "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"


class FakeOrganizationRepository:
    def __init__(self, memberships=None):
        self.memberships = memberships or []

    def get_active_memberships(self, user_id):
        return [
            membership
            for membership in self.memberships
            if membership.user_id == user_id
            and membership.status == "active"
        ]


class FakeAuditLogRepository:
    def __init__(self):
        self.global_calls = []
        self.organization_calls = []

    def list_recent(self, limit=3):
        self.global_calls.append(limit)
        return [{"id": "global-activity"}]

    def list_recent_for_organizations(
        self,
        organization_ids,
        limit=3,
    ):
        self.organization_calls.append(
            (organization_ids, limit)
        )
        return [{"id": "organization-activity"}]


def setup_activity_api(
    monkeypatch,
    principal,
    memberships=None,
):
    import api.activity as activity_api

    audit_repository = FakeAuditLogRepository()

    monkeypatch.setattr(
        activity_api,
        "get_request_principal",
        lambda request: principal,
    )
    monkeypatch.setattr(
        activity_api,
        "_organization_repository",
        FakeOrganizationRepository(memberships),
    )
    monkeypatch.setattr(
        activity_api,
        "_audit_log_repository",
        audit_repository,
    )

    return audit_repository


def make_membership(user_id, organization_id, role="HR Manager"):
    return SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role=role,
        status="active",
    )


def test_namespaced_hr_manager_role_uses_normalized_principal_role(
    monkeypatch,
):
    user_id = "hr-user-001"
    organization_id = "org-hr-001"

    principal = {
        "id": user_id,
        "roles": ["HR Manager"],
        "groups": [],
        "claims": [
            {
                "typ": (
                    "http://schemas.microsoft.com/ws/2008/06/"
                    "identity/claims/role"
                ),
                "val": "HR Manager",
            },
        ],
    }

    audit_repository = setup_activity_api(
        monkeypatch,
        principal,
        [make_membership(user_id, organization_id)],
    )

    response = client.get("/api/activity?limit=5")

    assert response.status_code == 200
    assert response.json()["activities"] == [
        {"id": "organization-activity"}
    ]
    assert audit_repository.global_calls == []
    assert audit_repository.organization_calls == [
        (frozenset({organization_id}), 5)
    ]


def test_administrator_group_receives_global_activity_scope(
    monkeypatch,
):
    principal = {
        "id": "admin-user-001",
        "roles": [],
        "groups": [ADMIN_GROUP_ID],
        "claims": [
            {"typ": "groups", "val": ADMIN_GROUP_ID},
        ],
    }

    audit_repository = setup_activity_api(
        monkeypatch,
        principal,
    )

    response = client.get("/api/activity")

    assert response.status_code == 200
    assert response.json()["activities"] == [
        {"id": "global-activity"}
    ]
    assert audit_repository.global_calls == [3]
    assert audit_repository.organization_calls == []


def test_employer_manager_alias_keeps_organization_scope(
    monkeypatch,
):
    user_id = "employer-user-001"
    organization_id = "org-employer-001"

    principal = {
        "id": user_id,
        "roles": ["Employer.Manager"],
        "groups": [EMPLOYER_GROUP_ID],
        "claims": [
            {"typ": "roles", "val": "Employer.Manager"},
            {"typ": "groups", "val": EMPLOYER_GROUP_ID},
        ],
    }

    audit_repository = setup_activity_api(
        monkeypatch,
        principal,
        [make_membership(user_id, organization_id, role="Employer Manager")],
    )

    response = client.get("/api/activity")

    assert response.status_code == 200
    assert response.json()["activities"] == [
        {"id": "organization-activity"}
    ]
    assert audit_repository.global_calls == []
    assert audit_repository.organization_calls == [
        (frozenset({organization_id}), 3)
    ]


def test_candidate_cannot_access_workplace_activity(monkeypatch):
    principal = {
        "id": "candidate-user-001",
        "roles": ["Candidate"],
        "groups": [],
        "claims": [
            {"typ": "roles", "val": "Candidate"},
        ],
    }

    audit_repository = setup_activity_api(
        monkeypatch,
        principal,
    )

    response = client.get("/api/activity")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Workplace activity access required"
    )
    assert audit_repository.global_calls == []
    assert audit_repository.organization_calls == []

def test_hr_manager_group_membership_grants_organization_scope(
    monkeypatch,
):
    user_id = "hr-group-user-001"
    organization_id = "org-hr-group-001"
    principal = {
        "id": user_id,
        "roles": [],
        "groups": [HR_GROUP_ID],
        "claims": [],
    }

    audit_repository = setup_activity_api(
        monkeypatch,
        principal,
        [make_membership(user_id, organization_id)],
    )

    response = client.get("/api/activity")

    assert response.status_code == 200
    assert response.json()["activities"] == [
        {"id": "organization-activity"}
    ]
    assert audit_repository.global_calls == []
    assert audit_repository.organization_calls == [
        (frozenset({organization_id}), 3)
    ]
