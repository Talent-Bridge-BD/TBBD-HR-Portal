from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.testclient import TestClient

from main import app
from api import administrator_candidate_approvals as api
from repositories.candidate_approvals import InMemoryCandidateApprovalRepository


def setup_api(monkeypatch):
    repository = InMemoryCandidateApprovalRepository()
    monkeypatch.setattr(api, "_repository", repository)

    def complete_profile(user_id):
        return SimpleNamespace(
            first_name="Test",
            email=f"{user_id}@example.test",
            phone="+8801000000000",
            location="Dhaka, Bangladesh",
            professional_title="Software Engineer",
            career_level="Mid-level",
            passport_country="Bangladesh",
            passport_expiry_date="2030-12-31",
            passport_status="valid",
            international_travel_readiness="ready",
            years_experience=5,
        )

    monkeypatch.setattr(
        api,
        "_candidate_repository",
        SimpleNamespace(
            get_candidate_id=lambda user_id: f"db-{user_id}",
            get_profile=complete_profile,
        ),
    )
    monkeypatch.setattr(
        api,
        "_document_repository",
        SimpleNamespace(
            list_documents=lambda candidate_id: [
                SimpleNamespace(document_type=document_type)
                for document_type in ("resume", "passport", "profile_photo")
            ],
        ),
    )
    monkeypatch.setattr(api, "require_admin", lambda request: {})
    monkeypatch.setattr(
        api,
        "get_request_principal",
        lambda request: {"id": "test-admin-001"},
    )
    return repository, TestClient(app)


def test_list_approvals_requires_administrator(monkeypatch):
    monkeypatch.setattr(
        api,
        "require_admin",
        lambda request: (_ for _ in ()).throw(
            HTTPException(status_code=403, detail="Administrator access required")
        ),
    )

    response = TestClient(app).get(
        "/api/administrator/candidate-approvals"
    )

    assert response.status_code == 403


def test_list_approvals_returns_items_and_pagination(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-001")
    repository.ensure_candidate("candidate-002")

    response = client.get(
        "/api/administrator/candidate-approvals",
        params={"limit": 1, "offset": 0},
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["limit"] == 1
    assert body["offset"] == 0
    assert body["has_more"] is True


def test_admin_can_approve_pending_candidate(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-001")

    response = client.post(
        "/api/administrator/candidate-approvals/candidate-001/review",
        json={
            "status": "approved",
            "approval_notes": "Profile reviewed",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["item"]["approval_status"] == "approved"
    assert body["item"]["reviewed_by"] == "test-admin-001"
    assert body["item"]["approval_notes"] == "Profile reviewed"


def test_repeat_review_cannot_overwrite_decision(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-001")

    first = client.post(
        "/api/administrator/candidate-approvals/candidate-001/review",
        json={"status": "approved"},
    )
    second = client.post(
        "/api/administrator/candidate-approvals/candidate-001/review",
        json={"status": "rejected"},
    )

    assert first.status_code == 200
    assert second.status_code == 409
    assert (
        repository.get_approval("candidate-001")["approval_status"]
        == "approved"
    )


def test_bulk_approval_reports_approved_and_skipped(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-001")
    repository.ensure_candidate("candidate-002")
    repository.review_candidate(
        "candidate-002",
        status="rejected",
        reviewed_by="another-admin",
    )

    response = client.post(
        "/api/administrator/candidate-approvals/bulk-approve",
        json={
            "entra_object_ids": ["candidate-001", "candidate-002"],
            "approval_notes": "Bulk review",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["approved_count"] == 1
    assert body["skipped_count"] == 1
    assert body["error_count"] == 0
    assert (
        repository.get_approval("candidate-001")["approval_status"]
        == "approved"
    )
    assert (
        repository.get_approval("candidate-002")["approval_status"]
        == "rejected"
    )




def test_admin_cannot_approve_candidate_missing_documents(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-incomplete")

    monkeypatch.setattr(
        api._document_repository,
        "list_documents",
        lambda candidate_id: [],
    )

    response = client.post(
        "/api/administrator/candidate-approvals/"
        "candidate-incomplete/review",
        json={"status": "approved"},
    )

    assert response.status_code == 422
    assert response.json()["detail"]["missing_items"] == [
        "Resume",
        "Passport document",
        "Profile photo",
    ]
    assert (
        repository.get_approval("candidate-incomplete")["approval_status"]
        == "pending"
    )


def test_admin_cannot_approve_when_profile_verification_fails(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-unverifiable")

    monkeypatch.setattr(
        api._candidate_repository,
        "get_profile",
        lambda user_id: None,
    )

    response = client.post(
        "/api/administrator/candidate-approvals/"
        "candidate-unverifiable/review",
        json={"status": "approved"},
    )

    assert response.status_code == 503
    assert (
        repository.get_approval("candidate-unverifiable")["approval_status"]
        == "pending"
    )


def test_bulk_approval_rejects_candidate_with_missing_documents(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-incomplete")
    repository.ensure_candidate("candidate-complete")

    original_list_documents = api._document_repository.list_documents

    monkeypatch.setattr(
        api._document_repository,
        "list_documents",
        lambda candidate_id: (
            [] if candidate_id == "db-candidate-incomplete"
            else original_list_documents(candidate_id)
        ),
    )

    response = client.post(
        "/api/administrator/candidate-approvals/bulk-approve",
        json={
            "entra_object_ids": [
                "candidate-incomplete",
                "candidate-complete",
            ],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["approved_count"] == 1
    assert body["error_count"] == 1

    incomplete_result = next(
        item for item in body["results"]
        if item["entra_object_id"] == "candidate-incomplete"
    )
    assert incomplete_result["status"] == "error"
    assert "missing_items" in incomplete_result

    assert (
        repository.get_approval("candidate-incomplete")["approval_status"]
        == "pending"
    )
    assert (
        repository.get_approval("candidate-complete")["approval_status"]
        == "approved"
    )


def test_invalid_review_status_is_rejected_by_api(monkeypatch):
    repository, client = setup_api(monkeypatch)
    repository.ensure_candidate("candidate-001")

    response = client.post(
        "/api/administrator/candidate-approvals/candidate-001/review",
        json={"status": "pending"},
    )

    assert response.status_code == 422
    assert (
        repository.get_approval("candidate-001")["approval_status"]
        == "pending"
    )
