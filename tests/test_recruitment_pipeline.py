import base64
import json

from fastapi.testclient import TestClient

import api.recruitment_pipeline as recruitment_api
from main import app
from models.organization import OrganizationMembership
from services.authorization import AuthorizationContext


def make_principal(principal_id, name, groups=None, roles=None):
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


def auth_headers(principal_id, principal):
    return {
        "X-MS-CLIENT-PRINCIPAL-ID": principal_id,
        "X-MS-CLIENT-PRINCIPAL-NAME": "test@example.com",
        "X-MS-CLIENT-PRINCIPAL": principal,
    }


def pipeline_response():
    return {
        "Applied": 4,
        "Screening": 3,
        "Interview": 2,
        "Trade Test": 1,
        "Medical": 1,
        "Visa Processing": 0,
        "Ticketing": 0,
        "Onboarding": 0,
        "Deployment": 0,
        "Completed": 0,
    }


def test_recruitment_pipeline_requires_authentication():
    client = TestClient(app)

    response = client.get("/api/recruitment/pipeline")

    assert response.status_code == 401


def test_recruitment_pipeline_requires_principal_id(monkeypatch):
    principal = make_principal(
        "user-001",
        "Test User",
        roles=["HR Manager"],
    )

    monkeypatch.setattr(
        recruitment_api,
        "get_request_principal",
        lambda request: {
            "claims": [
                {"typ": "roles", "val": "HR Manager"},
            ]
        },
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers={
            "X-MS-CLIENT-PRINCIPAL": principal,
        },
    )

    assert response.status_code == 401


def test_employee_cannot_access_recruitment_pipeline(monkeypatch):
    principal = make_principal(
        "employee-001",
        "Test Employee",
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("employee-001", principal),
    )

    assert response.status_code == 403


def test_candidate_cannot_access_recruitment_pipeline(monkeypatch):
    principal = make_principal(
        "candidate-001",
        "Test Candidate",
        roles=["Candidate"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("candidate-001", principal),
    )

    assert response.status_code == 403


def test_ordinary_employer_cannot_access_recruitment_pipeline(monkeypatch):
    principal = make_principal(
        "employer-001",
        "Test Employer",
        roles=["Employer"],
    )

    def unexpected_membership_lookup(self, user_id):
        raise AssertionError("Unauthorized Employer must be rejected before membership lookup")

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {"get_active_memberships": unexpected_membership_lookup},
        )(),
    )

    client = TestClient(app)
    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("employer-001", principal),
    )

    assert response.status_code == 403


def test_hr_manager_can_access_recruitment_pipeline(monkeypatch):
    expected = pipeline_response()

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: [
                        OrganizationMembership(
                            id="membership-001",
                            organization_id="org-001",
                            user_id=user_id,
                            role="HR Manager",
                            status="active",
                        )
                    ]
                )
            },
        )(),
    )

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        lambda context: (
            expected
            if context.organization_ids == frozenset({"org-001"})
            else {}
        ),
    )

    principal = make_principal(
        "hr-001",
        "Test HR Manager",
        roles=["HR Manager"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("hr-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_employer_manager_can_access_recruitment_pipeline(monkeypatch):
    expected = pipeline_response()

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: [
                        OrganizationMembership(
                            id="membership-001",
                            organization_id="org-001",
                            user_id=user_id,
                            role="Employer Manager",
                            status="active",
                        )
                    ]
                )
            },
        )(),
    )

    captured_context = {}

    def fake_get_pipeline_counts(context):
        captured_context["context"] = context
        return expected

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        fake_get_pipeline_counts,
    )

    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            return {
                "status": "active",
                "application_user_id": "canonical-app-user-001",
            }

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )

    principal = make_external_employer_principal()

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("employer-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected
    assert captured_context["context"].organization_ids == frozenset(
        {"org-001"}
    )
    assert captured_context["context"].is_global_administrator is False


def test_administrator_can_access_recruitment_pipeline_without_membership(
    monkeypatch,
):
    expected = pipeline_response()

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: []
                )
            },
        )(),
    )

    captured_context = {}

    def fake_get_pipeline_counts(context):
        captured_context["context"] = context
        return expected

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        fake_get_pipeline_counts,
    )

    principal = make_principal(
        "admin-001",
        "Test Administrator",
        roles=["Administrator"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("admin-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected
    assert captured_context["context"].organization_ids == frozenset()
    assert captured_context["context"].is_global_administrator is True


def test_hr_manager_without_memberships_gets_zero_pipeline(monkeypatch):
    expected = {
        "Applied": 0,
        "Screening": 0,
        "Interview": 0,
        "Trade Test": 0,
        "Medical": 0,
        "Visa Processing": 0,
        "Ticketing": 0,
        "Onboarding": 0,
        "Deployment": 0,
        "Completed": 0,
    }

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: []
                )
            },
        )(),
    )

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        lambda context: expected,
    )

    principal = make_principal(
        "hr-no-org-001",
        "HR Without Organization",
        roles=["HR Manager"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("hr-no-org-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_employer_manager_without_memberships_gets_zero_pipeline(monkeypatch):
    expected = {
        "Applied": 0,
        "Screening": 0,
        "Interview": 0,
        "Trade Test": 0,
        "Medical": 0,
        "Visa Processing": 0,
        "Ticketing": 0,
        "Onboarding": 0,
        "Deployment": 0,
        "Completed": 0,
    }

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: []
                )
            },
        )(),
    )

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        lambda context: expected,
    )

    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            return {
                "status": "active",
                "application_user_id": "canonical-app-user-002",
            }

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )

    principal = make_external_employer_principal(
        object_id="external-employer-no-org-001"
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("employer-no-org-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_recruitment_pipeline_preserves_exact_response_shape(monkeypatch):
    expected = pipeline_response()

    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": (
                    lambda self, user_id: []
                )
            },
        )(),
    )

    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        lambda context: expected,
    )

    principal = make_principal(
        "admin-shape-001",
        "Test Administrator",
        roles=["Administrator"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/recruitment/pipeline",
        headers=auth_headers("admin-shape-001", principal),
    )

    assert response.status_code == 200
    assert set(response.json()) == {
        "Applied",
        "Screening",
        "Interview",
        "Trade Test",
        "Medical",
        "Visa Processing",
        "Ticketing",
        "Onboarding",
        "Deployment",
        "Completed",
    }


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows
        self.executed_sql = None
        self.parameters = None

    def execute(self, sql, parameters=()):
        self.executed_sql = sql
        self.parameters = parameters

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows):
        self.cursor_instance = FakeCursor(rows)

    def cursor(self):
        return self.cursor_instance

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def test_repository_returns_zero_for_no_organizations(monkeypatch):
    from repositories.recruitment_pipeline import RecruitmentPipelineRepository

    repository = RecruitmentPipelineRepository()

    context = AuthorizationContext(
        user_id="user-no-org",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset(),
        is_global_administrator=False,
    )

    connection_created = {"value": False}

    def unexpected_connection():
        connection_created["value"] = True
        raise AssertionError(
            "Database connection should not be opened for zero organizations"
        )

    monkeypatch.setattr(repository, "_connection", unexpected_connection)

    result = repository.get_pipeline_counts(context)

    assert result == {
        "Applied": 0,
        "Screening": 0,
        "Interview": 0,
        "Trade Test": 0,
        "Medical": 0,
        "Visa Processing": 0,
        "Ticketing": 0,
        "Onboarding": 0,
        "Deployment": 0,
        "Completed": 0,
    }
    assert connection_created["value"] is False


def test_repository_scopes_non_global_users_by_job_organization(monkeypatch):
    from repositories.recruitment_pipeline import RecruitmentPipelineRepository

    repository = RecruitmentPipelineRepository()

    rows = [
        type("Row", (), {"workflow_status": "Applied", "total": 2})(),
        type("Row", (), {"workflow_status": "Interview", "total": 1})(),
    ]

    connection = FakeConnection(rows)

    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )

    context = AuthorizationContext(
        user_id="employer-001",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset({"org-001", "org-002"}),
        is_global_administrator=False,
    )

    result = repository.get_pipeline_counts(context)

    sql = connection.cursor_instance.executed_sql

    assert "dbo.candidates AS c" in sql
    assert "dbo.applications AS a" in sql
    assert "dbo.jobs AS j" in sql
    assert "a.candidate_id = c.id" in sql
    assert "j.id = a.job_id" in sql
    assert "j.organization_id IN (?, ?)" in sql
    assert "WHERE EXISTS" in sql

    assert set(connection.cursor_instance.parameters) == {
        "org-001",
        "org-002",
    }

    assert result["Applied"] == 2
    assert result["Interview"] == 1
    assert result["Screening"] == 0


def test_repository_uses_exists_to_prevent_duplicate_candidate_counts(
    monkeypatch,
):
    from repositories.recruitment_pipeline import RecruitmentPipelineRepository

    repository = RecruitmentPipelineRepository()

    rows = [
        type("Row", (), {"workflow_status": "Applied", "total": 3})(),
    ]

    connection = FakeConnection(rows)

    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )

    context = AuthorizationContext(
        user_id="employer-001",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset({"org-001"}),
        is_global_administrator=False,
    )

    result = repository.get_pipeline_counts(context)

    sql = connection.cursor_instance.executed_sql

    assert "WHERE EXISTS" in sql
    assert "SELECT 1" in sql
    assert result["Applied"] == 3


def test_repository_global_administrator_does_not_require_organization_scope(
    monkeypatch,
):
    from repositories.recruitment_pipeline import RecruitmentPipelineRepository

    repository = RecruitmentPipelineRepository()

    rows = [
        type("Row", (), {"workflow_status": "Applied", "total": 7})(),
        type("Row", (), {"workflow_status": "Completed", "total": 2})(),
    ]

    connection = FakeConnection(rows)

    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )

    context = AuthorizationContext(
        user_id="admin-001",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )

    result = repository.get_pipeline_counts(context)

    sql = connection.cursor_instance.executed_sql

    assert "FROM dbo.candidates" in sql
    assert "GROUP BY workflow_status" in sql
    assert "WHERE EXISTS" not in sql
    assert connection.cursor_instance.parameters == ()

    assert result["Applied"] == 7
    assert result["Completed"] == 2
    assert result["Medical"] == 0


def test_repository_ignores_unknown_workflow_status(monkeypatch):
    from repositories.recruitment_pipeline import RecruitmentPipelineRepository

    repository = RecruitmentPipelineRepository()

    rows = [
        type("Row", (), {"workflow_status": "Applied", "total": 5})(),
        type("Row", (), {"workflow_status": "UnexpectedStatus", "total": 99})(),
    ]

    connection = FakeConnection(rows)

    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )

    context = AuthorizationContext(
        user_id="admin-001",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )

    result = repository.get_pipeline_counts(context)

    assert result["Applied"] == 5
    assert "UnexpectedStatus" not in result


def make_external_employer_principal(
    object_id="external-object-001",
    audience="d5079e97-35ed-47cb-8f20-3f86875751a4",
    groups=None,
):
    claims = [
        {"typ": "name", "val": "External Employer Manager"},
        {
            "typ": "tid",
            "val": "c8573333-aad0-4a28-8e40-c20e17989f61",
        },
        {"typ": "oid", "val": object_id},
        {"typ": "aud", "val": audience},
    ]

    claims.extend(
        {"typ": "groups", "val": group}
        for group in (
            groups
            if groups is not None
            else ["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"]
        )
    )

    return base64.b64encode(
        json.dumps({"claims": claims}).encode("utf-8")
    ).decode("utf-8")


def test_external_employer_uses_canonical_application_user_id(monkeypatch):
    expected = pipeline_response()
    mapping_calls = []
    membership_user_ids = []

    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            mapping_calls.append(kwargs)
            return {
                "status": "active",
                "application_user_id": "canonical-app-user-001",
            }

    class FakeOrganizationRepository:
        def get_active_memberships(self, user_id):
            membership_user_ids.append(user_id)
            return [
                OrganizationMembership(
                    id="membership-external-001",
                    organization_id="org-001",
                    user_id=user_id,
                    role="Employer Manager",
                    status="active",
                )
            ]

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )
    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        FakeOrganizationRepository(),
    )
    monkeypatch.setattr(
        recruitment_api._repository,
        "get_pipeline_counts",
        lambda context: expected,
    )

    principal = make_external_employer_principal()

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 200
    assert response.json() == expected
    assert mapping_calls == [
        {
            "provider": "TBBDEmployerExternalID",
            "tenant_id": "c8573333-aad0-4a28-8e40-c20e17989f61",
            "external_object_id": "external-object-001",
        }
    ]
    assert membership_user_ids == ["canonical-app-user-001"]


def test_external_employer_without_mapping_is_rejected(monkeypatch):
    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            return None

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )

    principal = make_external_employer_principal()

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403


def test_external_employer_with_inactive_mapping_is_rejected(monkeypatch):
    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            return {
                "status": "revoked",
                "application_user_id": "canonical-app-user-001",
            }

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )

    principal = make_external_employer_principal()

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403


def test_external_employer_without_manager_group_is_rejected(monkeypatch):
    class UnexpectedIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            raise AssertionError("Mapping must not be queried")

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        UnexpectedIdentityMappingRepository(),
    )

    principal = make_external_employer_principal(groups=[])

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403


def test_external_employer_with_wrong_audience_is_rejected(monkeypatch):
    class UnexpectedIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            raise AssertionError("Mapping must not be queried")

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        UnexpectedIdentityMappingRepository(),
    )

    principal = make_external_employer_principal(
        audience="wrong-client-id"
    )

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Employer identity has an invalid tenant or audience"
    )



def test_external_employer_from_wrong_tenant_is_rejected(monkeypatch):
    class UnexpectedIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            raise AssertionError("Mapping must not be queried")

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        UnexpectedIdentityMappingRepository(),
    )

    principal = make_external_employer_principal()
    payload = json.loads(base64.b64decode(principal))

    for claim in payload["claims"]:
        if claim.get("typ") == "tid":
            claim["val"] = "319c9d59-c5f1-48d3-af49-4f959b5e02c1"

    principal = base64.b64encode(
        json.dumps(payload).encode("utf-8")
    ).decode("utf-8")

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Employer Manager access requires the configured External ID tenant"
    )


def test_external_employer_with_missing_application_user_id_is_rejected(
    monkeypatch,
):
    class FakeIdentityMappingRepository:
        def get_mapping(self, **kwargs):
            return {
                "status": "active",
                "application_user_id": "",
            }

    class UnexpectedOrganizationRepository:
        def get_active_memberships(self, user_id):
            raise AssertionError(
                "Organization membership must not be queried"
            )

    monkeypatch.setattr(
        recruitment_api,
        "_identity_mapping_repository",
        FakeIdentityMappingRepository(),
    )
    monkeypatch.setattr(
        recruitment_api,
        "_organization_repository",
        UnexpectedOrganizationRepository(),
    )

    principal = make_external_employer_principal()

    response = TestClient(app).get(
        "/api/recruitment/pipeline",
        headers=auth_headers("external-principal-001", principal),
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Employer identity mapping has no application user"
    )
