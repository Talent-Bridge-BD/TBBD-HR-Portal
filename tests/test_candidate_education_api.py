import pytest
from fastapi.testclient import TestClient

from main import app
from api import candidate as candidate_api
from repositories.application_roles import InMemoryApplicationRoleRepository
from repositories.candidate_education import InMemoryCandidateEducationRepository


class FakeApprovalRepository:
    def __init__(self, status="pending"):
        self.status = status

    def ensure_candidate(self, principal_id):
        return {"approval_status": self.status}


@pytest.fixture
def api_setup(monkeypatch):
    education_repository = InMemoryCandidateEducationRepository()
    approval_repository = FakeApprovalRepository("pending")

    role_repository = InMemoryApplicationRoleRepository()
    role_repository.grant_role("candidate-001", "Candidate")

    monkeypatch.setattr(
        candidate_api,
        "_education_repository",
        education_repository,
    )
    monkeypatch.setattr(
        candidate_api,
        "_approval_repository",
        approval_repository,
    )
    monkeypatch.setattr(
        candidate_api,
        "_application_role_repository",
        role_repository,
    )
    monkeypatch.setattr(
        candidate_api,
        "get_request_principal",
        lambda request: {
            "id": "candidate-001",
            "claims": [{"typ": "roles", "val": "Candidate"}],
        },
    )

    return TestClient(app), education_repository, approval_repository


def test_get_education_returns_candidate_profile(api_setup):
    client, repository, _ = api_setup

    repository.save_education(
        "candidate-001",
        {
            "highest_education": "Bachelor's Degree",
            "institution_name": "Example University",
            "field_of_study": "Engineering",
            "passing_year": "2024",
            "gpa_result": "3.75",
        },
    )

    response = client.get("/api/candidate/education")

    assert response.status_code == 200
    assert response.json()["education"] == {
        "highest_education": "Bachelor's Degree",
        "institution_name": "Example University",
        "field_of_study": "Engineering",
        "passing_year": "2024",
        "gpa_result": "3.75",
    }


def test_get_education_returns_empty_profile_when_not_saved(api_setup):
    client, _, _ = api_setup

    response = client.get("/api/candidate/education")

    assert response.status_code == 200
    assert "education" in response.json()
    assert isinstance(response.json()["education"], dict)


def test_put_education_saves_candidate_profile(api_setup):
    client, _, _ = api_setup

    response = client.put(
        "/api/candidate/education",
        json={
            "highest_education": "Bachelor's Degree",
            "institution_name": "Example University",
            "field_of_study": "Computer Science",
            "passing_year": "2024",
            "gpa_result": "3.80",
        },
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Education saved successfully."
    assert response.json()["education"]["highest_education"] == "Bachelor's Degree"
    assert response.json()["education"]["institution_name"] == "Example University"
    assert response.json()["education"]["field_of_study"] == "Computer Science"
    assert response.json()["education"]["passing_year"] == "2024"
    assert response.json()["education"]["gpa_result"] == "3.80"


@pytest.mark.parametrize(
    "passing_year",
    ["not-a-year", "1949", "2101"],
)
def test_put_education_rejects_invalid_passing_year(api_setup, passing_year):
    client, _, _ = api_setup

    response = client.put(
        "/api/candidate/education",
        json={"passing_year": passing_year},
    )

    assert response.status_code == 400
    assert "Passing year" in response.json()["detail"]


def test_pending_candidate_can_access_education_profile(api_setup):
    client, _, approval = api_setup
    approval.status = "pending"

    response = client.get("/api/candidate/education")

    assert response.status_code == 200


def test_pending_candidate_can_save_education_profile(api_setup):
    client, _, approval = api_setup
    approval.status = "pending"

    response = client.put(
        "/api/candidate/education",
        json={
            "highest_education": "Diploma",
            "institution_name": "Example Institute",
        },
    )

    assert response.status_code == 200


def test_rejected_candidate_cannot_access_education(api_setup):
    client, _, approval = api_setup
    approval.status = "rejected"

    response = client.get("/api/candidate/education")

    assert response.status_code == 403
    assert response.json()["detail"] == "Candidate approval was rejected. Profile-completion access is unavailable."


def test_user_without_candidate_role_cannot_access_education(
    api_setup,
    monkeypatch,
):
    client, _, _ = api_setup

    monkeypatch.setattr(
        candidate_api,
        "get_request_principal",
        lambda request: {
            "id": "unrelated-user",
            "claims": [],
        },
    )

    response = client.get("/api/candidate/education")

    assert response.status_code == 403
    assert response.json()["detail"] == "Candidate identity or role is required"


def test_pending_candidate_cannot_create_application(api_setup):
    client, _, approval = api_setup
    approval.status = "pending"

    response = client.post(
        "/api/candidate/applications",
        json={"job_id": "test-job"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Candidate approval is pending. Administrator approval is required "
        "to access this feature."
    )
