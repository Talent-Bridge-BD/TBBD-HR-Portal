import base64
import json

from fastapi.testclient import TestClient

import api.employer as employer_api
from main import app
from models.employer_dashboard import (
    EmployerDashboard,
    EmployerDashboardStats,
    EmployerPipeline,
)
from repositories.employer_dashboard import InMemoryEmployerDashboardRepository
from services.employer_dashboard import EmployerDashboardService
from services.local_auth import TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID


def make_principal(
    principal_id, name, groups=None, roles=None, tenant_id=None, audience=None, object_id=None
):
    claims = [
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
    if tenant_id:
        claims.append({"typ": "tid", "val": tenant_id})
    if audience:
        claims.append({"typ": "aud", "val": audience})
    if tenant_id:
        claims.append({"typ": "oid", "val": object_id or principal_id})
    principal = {"claims": claims}

    return base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("utf-8")


def test_employer_dashboard_requires_authentication():
    client = TestClient(app)

    response = client.get("/api/employer/dashboard")

    assert response.status_code == 401


def test_employer_manager_can_access_dashboard(monkeypatch):
    from types import SimpleNamespace
    dashboard = EmployerDashboard(
        employer_name="Test Employer",
        organization_name="Test Organization",
        stats=EmployerDashboardStats(3, 5, 12, 2),
        pipeline=EmployerPipeline(5, 3, 1, 0, 0, 0, 0, 0, 0, 0),
    )

    repository = InMemoryEmployerDashboardRepository(dashboard)

    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": lambda self, user_id: [
                    SimpleNamespace(
                        user_id=user_id,
                        organization_id="existing-org",
                        role="Employer Manager",
                        status="active",
                    )
                ],
                "list_active_organizations": lambda self: [
                    SimpleNamespace(
                        id="existing-org",
                        name="Test Organization",
                        status="active",
                    )
                ]
            },
        )(),
    )

    monkeypatch.setattr(
        employer_api,
        "_service",
        EmployerDashboardService(repository),
    )

    encoded_principal = make_principal(
        "user-001",
        "Test Employer",
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )

    client = TestClient(app)

    response = client.get(
        "/api/employer/dashboard?organization_id=existing-org",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "user-001",
            "X-MS-CLIENT-PRINCIPAL-NAME": "employer@example.com",
            "X-MS-CLIENT-PRINCIPAL": encoded_principal,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["employer_name"] == "Test Employer"
    assert data["organization_name"] == "Test Organization"
    assert data["stats"]["active_jobs"] == 3
    assert data["stats"]["new_applications"] == 5
    assert data["pipeline"]["applied"] == 5
    assert data["pipeline"]["screening"] == 3
    assert data["pipeline"]["interview"] == 1
    assert data["pipeline"]["trade_test"] == 0
    assert data["pipeline"]["medical"] == 0
    assert data["pipeline"]["visa_processing"] == 0
    assert data["pipeline"]["ticketing"] == 0
    assert data["pipeline"]["onboarding"] == 0
    assert data["pipeline"]["deployment"] == 0
    assert data["pipeline"]["completed"] == 0

def test_employee_cannot_access_employer_dashboard(monkeypatch):
    dashboard = EmployerDashboard(
        employer_name="Test Employer",
        organization_name="Test Organization",
        stats=EmployerDashboardStats(3, 5, 12, 2),
        pipeline=EmployerPipeline(5, 3, 1, 0, 0, 0, 0, 0, 0, 0),
    )

    repository = InMemoryEmployerDashboardRepository(dashboard)

    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": lambda self, user_id: []
            },
        )(),
    )

    monkeypatch.setattr(
        employer_api,
        "_service",
        EmployerDashboardService(repository),
    )

    encoded_principal = make_principal(
        "user-002",
        "Test Employee",
    )

    client = TestClient(app)

    response = client.get(
        "/api/employer/dashboard",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "user-002",
            "X-MS-CLIENT-PRINCIPAL-NAME": "employee@example.com",
            "X-MS-CLIENT-PRINCIPAL": encoded_principal,
        },
    )

    assert response.status_code == 403


def test_employer_external_identity_uses_mapped_application_user_and_membership(monkeypatch):
    from types import SimpleNamespace

    dashboard = EmployerDashboard(
        employer_name="Existing Employer",
        organization_name="Existing Organization",
        stats=EmployerDashboardStats(3, 5, 12, 2),
        pipeline=EmployerPipeline(5, 3, 1, 0, 0, 0, 0, 0, 0, 0),
    )
    monkeypatch.setattr(
        employer_api, "_service", EmployerDashboardService(
            InMemoryEmployerDashboardRepository(dashboard)
        ),
    )
    lookups = []
    monkeypatch.setattr(
        employer_api, "_identity_mapping_repository",
        type("FakeMappingRepository", (), {
            "get_mapping": lambda self, **kwargs: {
                "id": "mapping-001",
                "application_user_id": "canonical-existing-user",
                "status": "Active",
            }
        })(),
    )
    monkeypatch.setattr(
        employer_api, "_organization_repository",
        type("FakeOrganizationRepository", (), {
            "get_active_memberships": lambda self, user_id: (
                lookups.append(user_id) or [
                    SimpleNamespace(
                        user_id=user_id,
                        organization_id="existing-org",
                        role="Employer Manager",
                        status="active",
                    )
                ]
            ),
            "list_active_organizations": lambda self: [
                SimpleNamespace(
                    id="existing-org",
                    name="Existing Organization",
                    status="active",
                )
            ],
        })(),
    )

    encoded = make_principal(
        "new-employer-external-object-id",
        "Existing Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )
    response = TestClient(app).get(
        "/api/employer/dashboard?organization_id=existing-org",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "new-employer-external-object-id",
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )

    assert response.status_code == 200, response.text
    assert lookups == ["canonical-existing-user"]


def test_employer_external_identity_rejects_wrong_audience(monkeypatch):
    encoded = make_principal(
        "external-object-id",
        "Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience="wrong-client-id",
    )
    response = TestClient(app).get(
        "/api/employer/dashboard",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "external-object-id",
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )
    assert response.status_code == 401


def test_employer_external_identity_requires_active_employer_manager_membership(monkeypatch):
    encoded = make_principal(
        "external-object-id",
        "Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )
    monkeypatch.setattr(
        employer_api, "_identity_mapping_repository",
        type("FakeMappingRepository", (), {"get_mapping": lambda self, **kwargs: None})(),
    )
    monkeypatch.setattr(
        employer_api, "_organization_repository",
        type("FakeOrganizationRepository", (), {"get_active_memberships": lambda self, user_id: []})(),
    )
    response = TestClient(app).get(
        "/api/employer/dashboard",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "external-object-id",
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )
    assert response.status_code == 403


def test_unmapped_employer_external_identity_cannot_use_external_id_membership(
    monkeypatch,
):
    from types import SimpleNamespace

    external_object_id = "unmapped-employer-external-object-id"
    membership_lookups = []

    encoded = make_principal(
        external_object_id,
        "Unmapped Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )

    monkeypatch.setattr(
        employer_api,
        "_identity_mapping_repository",
        type(
            "FakeMappingRepository",
            (),
            {"get_mapping": lambda self, **kwargs: None},
        )(),
    )

    def get_memberships(self, user_id):
        membership_lookups.append(user_id)
        return [
            SimpleNamespace(
                user_id=user_id,
                organization_id="existing-org",
                role="Employer Manager",
                status="active",
            )
        ]

    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {"get_active_memberships": get_memberships},
        )(),
    )

    response = TestClient(app).get(
        "/api/employer/dashboard",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": external_object_id,
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )

    assert response.status_code == 403
    assert membership_lookups == []


def test_employer_external_identity_rejects_revoked_mapping(monkeypatch):
    encoded = make_principal(
        "external-object-id",
        "Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )
    monkeypatch.setattr(
        employer_api, "_identity_mapping_repository",
        type("FakeMappingRepository", (), {
            "get_mapping": lambda self, **kwargs: {
                "application_user_id": "canonical-existing-user",
                "status": "Revoked",
            }
        })(),
    )
    response = TestClient(app).get(
        "/api/employer/dashboard",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": "external-object-id",
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )
    assert response.status_code == 403


def test_get_principal_normalizes_employer_manager_role_alias(monkeypatch):
    from starlette.requests import Request

    principal = {
        "id": "employer-user-001",
        "name": "Test Employer",
        "roles": ["Employer.Manager"],
        "groups": [],
        "claims": [],
    }

    monkeypatch.setattr(
        employer_api,
        "get_request_principal",
        lambda request: principal,
    )

    request = Request({
        "type": "http",
        "headers": [],
    })

    principal_id, employer_name, roles, returned_principal = (
        employer_api._get_principal(request)
    )

    assert principal_id == "employer-user-001"
    assert employer_name == "Test Employer"
    assert roles == {"Employer Manager"}
    assert returned_principal is principal


def test_external_employer_dashboard_scopes_only_active_employer_manager_organizations(
    monkeypatch,
):
    from types import SimpleNamespace

    dashboard = EmployerDashboard(
        employer_name="Existing Employer",
        organization_name="Manager Organization",
        stats=EmployerDashboardStats(3, 5, 12, 2),
        pipeline=EmployerPipeline(5, 3, 1, 0, 0, 0, 0, 0, 0, 0),
    )

    captured = {}

    class CapturingService:
        def get_dashboard(self, *, context, employer_name, organization_id):
            captured["organization_ids"] = context.organization_ids
            captured["organization_id"] = organization_id
            return dashboard

    monkeypatch.setattr(employer_api, "_service", CapturingService())

    monkeypatch.setattr(
        employer_api,
        "_identity_mapping_repository",
        type(
            "FakeMappingRepository",
            (),
            {
                "get_mapping": lambda self, **kwargs: {
                    "application_user_id": "canonical-existing-user",
                    "status": "Active",
                }
            },
        )(),
    )

    def get_memberships(self, user_id):
        assert user_id == "canonical-existing-user"
        return [
            SimpleNamespace(
                user_id=user_id,
                organization_id="manager-org",
                role="Employer.Manager",
                status="active",
            ),
            SimpleNamespace(
                user_id=user_id,
                organization_id="hr-org",
                role="HR Manager",
                status="active",
            ),
            SimpleNamespace(
                user_id=user_id,
                organization_id="inactive-org",
                role="Employer Manager",
                status="inactive",
            ),
        ]

    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type(
            "FakeOrganizationRepository",
            (),
            {
                "get_active_memberships": get_memberships,
                "list_active_organizations": lambda self: [
                    type(
                        "ActiveOrganization",
                        (),
                        {"id": "manager-org"},
                    )()
                ],
            },
        )(),
    )

    external_object_id = "external-role-scope-object-id"
    encoded = make_principal(
        external_object_id,
        "Existing Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        object_id=external_object_id,
        groups=["2f2e6a59-1e61-4467-8642-3a76cf8aa8d1"],
    )

    response = TestClient(app).get(
        "/api/employer/dashboard?organization_id=manager-org",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": external_object_id,
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )

    assert response.status_code == 200, response.text
    assert captured["organization_ids"] == frozenset(
        {"manager-org"}
    )
    assert captured["organization_id"] == "manager-org"


def test_external_ordinary_employer_receives_restricted_dashboard(monkeypatch):
    from types import SimpleNamespace

    dashboard = EmployerDashboard(
        employer_name="Ordinary Employer",
        organization_name="Employer Organization",
        stats=EmployerDashboardStats(4, 8, 15, 3),
        pipeline=EmployerPipeline(5, 3, 1, 1, 1, 1, 1, 1, 1, 1),
    )
    monkeypatch.setattr(
        employer_api,
        "_service",
        EmployerDashboardService(
            InMemoryEmployerDashboardRepository(dashboard)
        ),
    )
    monkeypatch.setattr(
        employer_api,
        "_identity_mapping_repository",
        type("FakeMappingRepository", (), {
            "get_mapping": lambda self, **kwargs: {
                "application_user_id": "ordinary-canonical-user",
                "status": "Active",
            }
        })(),
    )

    membership_roles = []

    def get_memberships(self, user_id):
        assert user_id == "ordinary-canonical-user"
        memberships = [
            ("employer-org", "Employer", "active"),
            ("manager-org", "Employer Manager", "active"),
            ("hr-org", "HR Manager", "active"),
            ("inactive-org", "Employer", "inactive"),
        ]
        membership_roles.extend(role for _, role, _ in memberships)
        return [
            SimpleNamespace(
                user_id=user_id,
                organization_id=org_id,
                role=role,
                status=status,
            )
            for org_id, role, status in memberships
        ]

    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type("FakeOrganizationRepository", (), {
            "get_active_memberships": get_memberships,
            "list_active_organizations": lambda self: [
                SimpleNamespace(id="employer-org", name="Employer Organization"),
                SimpleNamespace(id="manager-org", name="Manager Organization"),
                SimpleNamespace(id="hr-org", name="HR Organization"),
            ],
        })(),
    )

    external_object_id = "ordinary-employer-external-object-id"
    encoded = make_principal(
        external_object_id,
        "Ordinary Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        object_id=external_object_id,
    )

    response = TestClient(app).get(
        "/api/employer/dashboard?organization_id=employer-org",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": external_object_id,
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["organization_name"] == "Employer Organization"
    assert data["stats"] == {
        "active_jobs": 4,
        "new_applications": 0,
        "candidates_pipeline": 0,
        "interviews_upcoming": 0,
    }
    assert data["pipeline"] == {
        "applied": 0,
        "screening": 0,
        "interview": 0,
        "trade_test": 0,
        "medical": 0,
        "visa_processing": 0,
        "ticketing": 0,
        "onboarding": 0,
        "deployment": 0,
        "completed": 0,
    }


def test_external_ordinary_employer_cannot_access_another_members_organization(
    monkeypatch,
):
    from types import SimpleNamespace

    monkeypatch.setattr(
        employer_api,
        "_identity_mapping_repository",
        type("FakeMappingRepository", (), {
            "get_mapping": lambda self, **kwargs: {
                "application_user_id": "ordinary-canonical-user",
                "status": "Active",
            }
        })(),
    )
    monkeypatch.setattr(
        employer_api,
        "_organization_repository",
        type("FakeOrganizationRepository", (), {
            "get_active_memberships": lambda self, user_id: [
                SimpleNamespace(
                    user_id=user_id,
                    organization_id="employer-org",
                    role="Employer",
                    status="active",
                )
            ],
            "list_active_organizations": lambda self: [
                SimpleNamespace(id="employer-org"),
                SimpleNamespace(id="other-org"),
            ],
        })(),
    )

    external_object_id = "ordinary-employer-isolation-object-id"
    encoded = make_principal(
        external_object_id,
        "Ordinary Employer",
        tenant_id=employer_api.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        audience=TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        object_id=external_object_id,
    )

    response = TestClient(app).get(
        "/api/employer/dashboard?organization_id=other-org",
        headers={
            "X-MS-CLIENT-PRINCIPAL-ID": external_object_id,
            "X-MS-CLIENT-PRINCIPAL": encoded,
        },
    )

    assert response.status_code == 403
