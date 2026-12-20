from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import tasks as task_api
from models.task import Task, TaskStatus
from repositories.tasks import InMemoryTaskRepository
from services.authorization import AuthorizationContext


ORG_A = "11111111-1111-4111-8111-111111111111"
ORG_B = "22222222-2222-4222-8222-222222222222"
ORG_C = "33333333-3333-4333-8333-333333333333"
EMPLOYEE_ID = "employee-1"


class FakeOrganizationRepository:
    def __init__(self, memberships=(), active_organizations=()):
        self.memberships = list(memberships)
        self.active_organizations = list(active_organizations)

    def get_active_memberships(self, user_id):
        return [
            item
            for item in self.memberships
            if item.user_id.casefold() == user_id.casefold()
            and item.status.casefold() == "active"
        ]

    def list_active_organizations(self):
        return self.active_organizations


class FakeAuditRepository:
    def create_log(self, **kwargs):
        return "audit-test"


def _membership(organization_id, status="active"):
    return SimpleNamespace(
        user_id=EMPLOYEE_ID,
        organization_id=organization_id,
        role="Employee",
        status=status,
    )


def _task(task_id, organization_id):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return Task(
        id=task_id,
        organization_id=organization_id,
        title=f"Task {task_id}",
        description="",
        assigned_to_user_id=EMPLOYEE_ID,
        assigned_by_user_id="hr-1",
        status=TaskStatus.PENDING,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def scoped_client(monkeypatch):
    app = FastAPI()
    app.include_router(task_api.router)
    repository = InMemoryTaskRepository()
    organizations = FakeOrganizationRepository(
        memberships=[_membership(ORG_A)],
        active_organizations=[
            SimpleNamespace(id=ORG_A),
            SimpleNamespace(id=ORG_B),
        ],
    )
    monkeypatch.setattr(task_api, "_task_repository", repository)
    monkeypatch.setattr(task_api, "_organization_repository", organizations)
    monkeypatch.setattr(task_api, "_audit_log_repository", FakeAuditRepository())
    monkeypatch.setattr(
        task_api,
        "get_request_principal",
        lambda request: {"id": EMPLOYEE_ID, "email": "employee@example.com"},
    )
    context = {
        "value": AuthorizationContext(
            user_id=EMPLOYEE_ID,
            roles=frozenset({"Employee"}),
            organization_ids=frozenset({ORG_A}),
            is_global_administrator=False,
        )
    }
    monkeypatch.setattr(
        task_api, "_get_authorization_context", lambda request: context["value"]
    )
    return TestClient(app), context, repository, organizations


def test_employee_list_excludes_tasks_without_active_membership_in_their_org(
    scoped_client,
):
    http, _, repository, organizations = scoped_client
    organizations.memberships.extend(
        [
            _membership(ORG_B, status="inactive"),
            # ORG_C intentionally has no membership record.
        ]
    )
    repository.create(_task("in-scope", ORG_A))
    repository.create(_task("inactive-membership", ORG_B))
    repository.create(_task("no-membership", ORG_C))

    response = http.get("/api/tasks")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["in-scope"]


@pytest.mark.parametrize("membership_state", ["missing", "inactive"])
@pytest.mark.parametrize("method", ["get", "patch"])
def test_employee_cannot_read_or_update_task_without_active_org_membership(
    scoped_client, membership_state, method
):
    http, _, repository, organizations = scoped_client
    if membership_state == "inactive":
        organizations.memberships.append(_membership(ORG_B, status="inactive"))
    repository.create(_task("out-of-scope", ORG_B))

    if method == "get":
        response = http.get("/api/tasks/out-of-scope")
    else:
        response = http.patch(
            "/api/tasks/out-of-scope/status", json={"status": "completed"}
        )

    assert response.status_code == 404


def test_administrator_list_contains_only_tasks_in_active_organizations(
    scoped_client,
):
    http, context, repository, _ = scoped_client
    context["value"] = AuthorizationContext(
        user_id="admin-1",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )
    repository.create(_task("active-a", ORG_A))
    repository.create(_task("active-b", ORG_B))
    repository.create(_task("inactive-org", ORG_C))

    response = http.get("/api/tasks")

    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {"active-a", "active-b"}
