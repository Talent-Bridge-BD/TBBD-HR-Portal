import base64
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

import api.screening as screening_api
from main import app


ORGANIZATION_ID = "005F50D3-26AB-F111-9B32-000D3AC9134A"
APPLICATION_ID = "application-001"
EMPLOYER_MANAGER_GROUP_ID = "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"


def make_principal(principal_id="user-001", groups=None):
    principal = {
        "claims": [
            {"typ": "name", "val": "Test Employer"},
            *[
                {"typ": "groups", "val": group}
                for group in (groups or [])
            ],
        ]
    }
    return base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("utf-8")


def auth_headers(groups=None):
    return {
        "X-MS-CLIENT-PRINCIPAL-ID": "user-001",
        "X-MS-CLIENT-PRINCIPAL-NAME": "employer@example.test",
        "X-MS-CLIENT-PRINCIPAL": make_principal(groups=groups),
    }


def fake_organization_repository(role="Employer"):
    return type(
        "FakeOrganizationRepository",
        (),
        {
            "get_active_memberships": lambda self, user_id: [
                SimpleNamespace(
                    user_id=user_id,
                    organization_id=ORGANIZATION_ID,
                    status="active",
                    role=role,
                )
            ]
        },
    )()


def fake_application_repository():
    return type(
        "FakeApplicationRepository",
        (),
        {
            "get_application": lambda self, organization_id, application_id: (
                SimpleNamespace(
                    candidate_id="candidate-001",
                    candidate_email="candidate@example.test",
                    job_id="job-001",
                    job_title="Test Position",
                )
            )
        },
    )()


def test_screening_standard_employer_can_read_assessment(monkeypatch):
    monkeypatch.setattr(
        screening_api,
        "_organization_repository",
        fake_organization_repository("Employer"),
    )
    monkeypatch.setattr(
        screening_api,
        "_application_repository",
        fake_application_repository(),
    )
    monkeypatch.setattr(
        screening_api,
        "_screening_service",
        type(
            "FakeScreeningService",
            (),
            {
                "get_by_application": lambda self, application_id: None,
            },
        )(),
    )

    response = TestClient(app).get(
        f"/api/screening/application/{APPLICATION_ID}"
        f"?organization_id={ORGANIZATION_ID}",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json() == {"screening": None}


def test_screening_standard_employer_cannot_update(monkeypatch):
    monkeypatch.setattr(
        screening_api,
        "_organization_repository",
        fake_organization_repository("Employer"),
    )
    monkeypatch.setattr(
        screening_api,
        "_application_repository",
        type(
            "FakeApplicationRepository",
            (),
            {
                "get_application": lambda self, *args: (
                    (_ for _ in ()).throw(
                        AssertionError("Application lookup must not be called")
                    )
                )
            },
        )(),
    )
    monkeypatch.setattr(
        screening_api,
        "_screening_service",
        type(
            "FakeScreeningService",
            (),
            {
                "save": lambda self, **kwargs: (
                    (_ for _ in ()).throw(
                        AssertionError("Screening save must not be called")
                    )
                )
            },
        )(),
    )

    response = TestClient(app).put(
        f"/api/screening/application/{APPLICATION_ID}"
        f"?organization_id={ORGANIZATION_ID}",
        headers=auth_headers(),
        json={"basic_eligibility": "Yes"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "HR Manager or Administrator role is required"
    )


def test_screening_employer_manager_cannot_update(monkeypatch):
    monkeypatch.setattr(
        screening_api,
        "_organization_repository",
        fake_organization_repository("Employer Manager"),
    )
    monkeypatch.setattr(
        screening_api,
        "_application_repository",
        type(
            "FakeApplicationRepository",
            (),
            {
                "get_application": lambda self, *args: (
                    (_ for _ in ()).throw(
                        AssertionError("Application lookup must not be called")
                    )
                )
            },
        )(),
    )

    response = TestClient(app).put(
        f"/api/screening/application/{APPLICATION_ID}"
        f"?organization_id={ORGANIZATION_ID}",
        headers=auth_headers(
            groups=[EMPLOYER_MANAGER_GROUP_ID],
        ),
        json={"basic_eligibility": "Yes"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "HR Manager or Administrator role is required"
    )
