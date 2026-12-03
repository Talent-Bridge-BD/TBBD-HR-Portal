import pytest
from fastapi.testclient import TestClient

from main import app
from api import candidate as candidate_api
from repositories.candidate import InMemoryCandidateRepository
from repositories.candidate_approvals import InMemoryCandidateApprovalRepository
from repositories.application_roles import InMemoryApplicationRoleRepository
from services.local_auth import TBBD_EXTERNAL_ID_TENANT_ID


client = TestClient(app)


@pytest.fixture
def onboarding_setup(monkeypatch):
    roles = InMemoryApplicationRoleRepository()
    candidates = InMemoryCandidateRepository()
    approvals = InMemoryCandidateApprovalRepository()
    principal = {
        "id": "test-new-candidate",
        "tenant_id": TBBD_EXTERNAL_ID_TENANT_ID,
        "audiences": ["f9ba8736-f7fa-4553-a305-5b187f0c4152"],
        "email": "candidate.test@example.com",
        "claims": [],
    }

    monkeypatch.setattr(candidate_api, "_application_role_repository", roles)
    monkeypatch.setattr(candidate_api, "_repository", candidates)
    monkeypatch.setattr(candidate_api, "_approval_repository", approvals)
    monkeypatch.setattr(
        candidate_api,
        "get_request_principal",
        lambda request: principal,
    )

    return principal, roles, candidates, approvals


def test_first_candidate_onboarding_creates_role_and_pending_approval(
    onboarding_setup,
):
    principal, roles, candidates, approvals = onboarding_setup

    response = client.post("/api/candidate/onboarding")

    assert response.status_code == 200, response.text
    assert roles.has_role(principal["id"], "Candidate")
    assert candidates.get_profile(principal["id"]) is not None
    assert response.json()["approval_status"] == "pending"


def test_repeat_onboarding_does_not_duplicate_or_revoke_candidate(
    onboarding_setup,
):
    principal, roles, candidates, approvals = onboarding_setup

    first = client.post("/api/candidate/onboarding")
    second = client.post("/api/candidate/onboarding")

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert roles.assignment_status(principal["id"], "Candidate") == "active"
    assert second.json()["approval_status"] == "pending"


@pytest.mark.parametrize("status", ["revoked", "inactive"])
def test_onboarding_does_not_reactivate_revoked_or_inactive_role(
    onboarding_setup, status
):
    principal, roles, candidates, approvals = onboarding_setup
    roles._roles[(principal["id"], "Candidate")] = status

    response = client.post("/api/candidate/onboarding")

    assert response.status_code == 403
    assert roles.assignment_status(principal["id"], "Candidate") == status


def test_onboarding_rejects_employer_portal_audience(onboarding_setup):
    principal, roles, candidates, approvals = onboarding_setup
    principal["audiences"] = ["d5079e97-35ed-47cb-8f20-3f86875751a4"]
    response = client.post("/api/candidate/onboarding")
    assert response.status_code == 403
    assert roles.assignment_status(principal["id"], "Candidate") is None
    assert candidates.get_profile(principal["id"]) is None


def test_onboarding_rejects_wrong_tenant_without_assigning_role(
    onboarding_setup,
):
    principal, roles, candidates, approvals = onboarding_setup
    principal["tenant_id"] = "unrelated-tenant"

    response = client.post("/api/candidate/onboarding")

    assert response.status_code == 403
    assert roles.assignment_status(principal["id"], "Candidate") is None


def test_onboarding_rejects_missing_authenticated_identity(
    onboarding_setup, monkeypatch
):
    principal, roles, candidates, approvals = onboarding_setup
    monkeypatch.setattr(candidate_api, "get_request_principal", lambda request: None)

    response = client.post("/api/candidate/onboarding")

    assert response.status_code == 401
    assert roles.assignment_status(principal["id"], "Candidate") is None


def test_missing_email_does_not_assign_role_or_create_profile(
    onboarding_setup,
):
    principal, roles, candidates, approvals = onboarding_setup
    principal["email"] = None
    principal["claims"] = []

    response = client.post("/api/candidate/onboarding")

    assert response.status_code == 400
    assert roles.assignment_status(principal["id"], "Candidate") is None
    assert candidates.get_profile(principal["id"]) is None
    assert approvals.get_approval(principal["id"]) is None


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_repeat_onboarding_preserves_existing_approval_decision(
    onboarding_setup, decision
):
    principal, roles, candidates, approvals = onboarding_setup

    first = client.post("/api/candidate/onboarding")
    assert first.status_code == 200, first.text

    reviewed = approvals.review_candidate(
        principal["id"],
        status=decision,
        reviewed_by="test-reviewer",
        approval_notes="Regression test",
    )
    assert reviewed is not None
    assert reviewed["approval_status"] == decision

    second = client.post("/api/candidate/onboarding")

    assert second.status_code == 200, second.text
    assert second.json()["approval_status"] == decision
    assert approvals.get_approval(principal["id"])["approval_status"] == decision
