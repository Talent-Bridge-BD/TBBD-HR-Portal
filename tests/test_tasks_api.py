from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from models.task import Task, TaskStatus
from repositories.tasks import InMemoryTaskRepository
from services.authorization import AuthorizationContext
from api import tasks as task_api


class FakeOrganizationRepository:
    def __init__(self, memberships=(), organizations=()):
        self.memberships = list(memberships)
        self.organizations = list(organizations)

    def get_active_memberships(self, user_id):
        return [
            item for item in self.memberships
            if item.user_id == user_id and item.status == "active"
        ]

    def list_active_organizations(self):
        return self.organizations

    def list_members(self, organization_id):
        return [
            item for item in self.memberships
            if item.organization_id == organization_id
        ]


class FakeAuditRepository:
    def __init__(self):
        self.events = []

    def create_log(self, **kwargs):
        self.events.append(kwargs)
        return "audit-1"


class FakeUserProfileRepository:
    def get_profiles(self, user_ids):
        profiles = {
            "employee-1": SimpleNamespace(full_name="Employee One"),
            "employee-2": SimpleNamespace(full_name=""),
        }
        return {
            user_id: profiles[user_id]
            for user_id in user_ids
            if user_id in profiles
        }


def membership(user_id, organization_id="11111111-1111-4111-8111-111111111111", role="Employee", status="active"):
    return SimpleNamespace(
        user_id=user_id, organization_id=organization_id,
        role=role, status=status,
    )


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(task_api.router)
    repository = InMemoryTaskRepository()
    organizations = FakeOrganizationRepository(
        memberships=[
            membership("hr-1", role="HR Manager"),
            membership("employee-1"),
            membership("employee-2"),
            membership("employee-2", "22222222-2222-4222-8222-222222222222"),
        ],
        organizations=[
            SimpleNamespace(id="11111111-1111-4111-8111-111111111111"),
            SimpleNamespace(id="22222222-2222-4222-8222-222222222222"),
        ],
    )
    audit = FakeAuditRepository()
    profiles = FakeUserProfileRepository()
    monkeypatch.setattr(task_api, "_task_repository", repository)
    monkeypatch.setattr(task_api, "_organization_repository", organizations)
    monkeypatch.setattr(task_api, "_user_profile_repository", profiles)
    monkeypatch.setattr(task_api, "_audit_log_repository", audit)
    monkeypatch.setattr(
        task_api, "get_request_principal",
        lambda request: {"id": "actor", "email": "actor@example.com", "name": "Actor"},
    )
    state = {"context": AuthorizationContext(
        user_id="hr-1",
        roles=frozenset({"HR Manager"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}),
        is_global_administrator=False,
    )}
    monkeypatch.setattr(
        task_api, "_get_authorization_context",
        lambda request: state["context"],
    )
    return TestClient(app), state, repository, organizations, audit


def make_task(task_id="task-1", assignee="employee-1", organization="11111111-1111-4111-8111-111111111111"):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return Task(
        id=task_id, organization_id=organization, title="Prepare induction",
        description="", assigned_to_user_id=assignee,
        assigned_by_user_id="hr-1", status=TaskStatus.PENDING,
        created_at=now, updated_at=now,
    )


def test_hr_manager_can_create_task_for_active_employee_in_authorized_org(client):
    http, state, repo, _, audit = client
    response = http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "Prepare induction",
        "assigned_to_user_id": "employee-1",
    })
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["assigned_to_user_id"] == "employee-1"
    assert body["assigned_by_user_id"] == "hr-1"
    assert audit.events[0]["action"] == "create"


def test_hr_manager_cannot_create_outside_authorized_organization(client):
    http, _, _, _, _ = client
    response = http.post("/api/tasks", json={
        "organization_id": "22222222-2222-4222-8222-222222222222",
        "title": "Cross-org task",
        "assigned_to_user_id": "employee-2",
    })
    assert response.status_code == 403


def test_task_assignee_must_have_active_employee_membership(client):
    http, _, _, organizations, _ = client
    organizations.memberships = [
        membership("hr-1", role="HR Manager"),
        membership("employee-1", status="inactive"),
    ]
    response = http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "No active membership",
        "assigned_to_user_id": "employee-1",
    })
    assert response.status_code == 400


def test_administrator_can_assign_in_existing_org(client):
    http, state, _, _, _ = client
    state["context"] = AuthorizationContext(
        user_id="admin-1", roles=frozenset({"Administrator"}),
        organization_ids=frozenset(), is_global_administrator=True,
    )
    response = http.post("/api/tasks", json={
        "organization_id": "22222222-2222-4222-8222-222222222222",
        "title": "Org 2 task",
        "assigned_to_user_id": "employee-2",
    })
    assert response.status_code == 201, response.text


def test_administrator_can_read_task_in_active_org(client):
    http, state, repo, _, _ = client
    repo.create(make_task("admin-active"))
    state["context"] = AuthorizationContext(
        user_id="admin-1",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )

    response = http.get("/api/tasks/admin-active")

    assert response.status_code == 200
    assert response.json()["id"] == "admin-active"


def test_administrator_cannot_read_task_in_inactive_org(client):
    http, state, repo, organizations, _ = client
    repo.create(make_task(
        "admin-inactive",
        organization="22222222-2222-4222-8222-222222222222",
    ))
    organizations.organizations = [
        SimpleNamespace(id="11111111-1111-4111-8111-111111111111")
    ]
    state["context"] = AuthorizationContext(
        user_id="admin-1",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )

    response = http.get("/api/tasks/admin-inactive")

    assert response.status_code == 404


def test_employee_list_contains_only_own_tasks(client):
    http, state, repo, _, _ = client
    repo.create(make_task("mine", "employee-1"))
    repo.create(make_task("theirs", "employee-2"))
    state["context"] = AuthorizationContext(
        user_id="employee-1", roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}), is_global_administrator=False,
    )
    response = http.get("/api/tasks")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["mine"]


def test_employee_can_update_only_own_task_status(client):
    http, state, repo, _, audit = client
    repo.create(make_task("mine", "employee-1"))
    state["context"] = AuthorizationContext(
        user_id="employee-1", roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}), is_global_administrator=False,
    )
    response = http.patch("/api/tasks/mine/status", json={"status": "completed"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "completed"
    assert audit.events[-1]["action"] == "status_update"


def test_employee_cannot_read_another_employees_task(client):
    http, state, repo, _, _ = client
    repo.create(make_task("other", "employee-2"))
    state["context"] = AuthorizationContext(
        user_id="employee-1", roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}), is_global_administrator=False,
    )
    response = http.get("/api/tasks/other")
    assert response.status_code == 404


def test_employee_cannot_update_another_employees_task(client):
    http, state, repo, _, _ = client
    repo.create(make_task("other", "employee-2"))
    state["context"] = AuthorizationContext(
        user_id="employee-1", roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}), is_global_administrator=False,
    )
    response = http.patch("/api/tasks/other/status", json={"status": "completed"})
    assert response.status_code == 404


def test_hr_manager_cannot_read_task_outside_organization_scope(client):
    http, _, repo, _, _ = client
    repo.create(make_task("outside", "employee-2", "22222222-2222-4222-8222-222222222222"))
    response = http.get("/api/tasks/outside")
    assert response.status_code == 404


def test_employer_manager_alone_has_no_staff_task_access(client):
    http, state, _, _, _ = client
    state["context"] = AuthorizationContext(
        user_id="employer-manager-1",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}),
        is_global_administrator=False,
    )
    assert http.get("/api/tasks").status_code == 403
    assert http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "Not allowed",
        "assigned_to_user_id": "employee-1",
    }).status_code == 403


def test_employee_cannot_reopen_completed_task(client):
    http, state, repo, _, _ = client
    repo.create(make_task("done", "employee-1"))
    repo.update_status(
        "done", TaskStatus.PENDING, TaskStatus.COMPLETED,
        datetime.now(timezone.utc).replace(tzinfo=None),
        datetime.now(timezone.utc).replace(tzinfo=None),
    )
    state["context"] = AuthorizationContext(
        user_id="employee-1", roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}), is_global_administrator=False,
    )
    response = http.patch("/api/tasks/done/status", json={"status": "in_progress"})
    assert response.status_code == 400


def test_hr_manager_list_is_limited_to_authorized_organizations(client):
    http, _, repo, _, _ = client
    repo.create(make_task("inside", "employee-1"))
    repo.create(make_task("outside", "employee-2", "22222222-2222-4222-8222-222222222222"))
    response = http.get("/api/tasks")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ["inside"]


def test_administrator_cannot_create_task_for_unknown_or_inactive_org(client):
    http, state, _, _, _ = client
    state["context"] = AuthorizationContext(
        user_id="admin-1", roles=frozenset({"Administrator"}),
        organization_ids=frozenset(), is_global_administrator=True,
    )
    response = http.post("/api/tasks", json={
        "organization_id": "33333333-3333-4333-8333-333333333333",
        "title": "Unknown organization",
        "assigned_to_user_id": "employee-1",
    })
    assert response.status_code == 400


def test_hr_manager_employee_membership_alone_does_not_grant_manager_task_scope(client):
    http, _, _, organizations, _ = client
    organizations.memberships = [
        membership("hr-1", role="Employee"),
        membership("employee-1"),
    ]
    response = http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "HR scope must be explicit",
        "assigned_to_user_id": "employee-1",
    })
    assert response.status_code == 403


def test_repository_rejects_stale_status_update(client):
    _, _, repo, _, _ = client
    task = make_task("race", "employee-1")
    repo.create(task)
    stale_update = repo.update_status(
        "race",
        TaskStatus.IN_PROGRESS,
        TaskStatus.COMPLETED,
        datetime.now(timezone.utc).replace(tzinfo=None),
        datetime.now(timezone.utc).replace(tzinfo=None),
    )
    assert stale_update is None

def test_create_reports_audit_failure_without_undoing_created_task(client):
    http, _, repo, _, audit = client

    def fail_audit(**kwargs):
        raise RuntimeError("audit storage unavailable")

    audit.create_log = fail_audit
    response = http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "Audit failure create test",
        "assigned_to_user_id": "employee-1",
    })

    assert response.status_code == 500
    detail = response.json()["detail"].lower()
    assert "task was created" in detail
    assert "do not retry" in detail
    created_tasks = repo.list_for_assignee("employee-1")
    assert len(created_tasks) == 1
    assert created_tasks[0].title == "Audit failure create test"


def test_status_update_reports_audit_failure_without_undoing_update(client):
    http, state, repo, _, audit = client
    repo.create(make_task("audit-status", "employee-1"))
    state["context"] = AuthorizationContext(
        user_id="employee-1",
        roles=frozenset({"Employee"}),
        organization_ids=frozenset({
            "11111111-1111-4111-8111-111111111111"
        }),
        is_global_administrator=False,
    )

    def fail_audit(**kwargs):
        raise RuntimeError("audit storage unavailable")

    audit.create_log = fail_audit
    response = http.patch(
        "/api/tasks/audit-status/status",
        json={"status": "in_progress"},
    )

    assert response.status_code == 500
    detail = response.json()["detail"].lower()
    assert "task status was updated" in detail
    assert "do not retry" in detail
    assert repo.get("audit-status").status == TaskStatus.IN_PROGRESS



def test_create_rejects_whitespace_only_title(client):
    http, _, repo, _, _ = client
    before = repo.list_for_assignee("employee-1")

    response = http.post("/api/tasks", json={
        "organization_id": "11111111-1111-4111-8111-111111111111",
        "title": "   \t  ",
        "assigned_to_user_id": "employee-1",
    })

    assert response.status_code == 422
    assert repo.list_for_assignee("employee-1") == before



def test_hr_manager_assignee_roster_contains_only_active_employees_in_authorized_org(client):
    http, _, _, _, _ = client
    response = http.get(
        "/api/tasks/assignees?organization_id=11111111-1111-4111-8111-111111111111"
    )
    assert response.status_code == 200
    assert response.json() == [
        {"user_id": "employee-1", "display_name": "Employee One"},
        {"user_id": "employee-2", "display_name": "employee-2"},
    ]


def test_hr_manager_cannot_read_assignee_roster_outside_authorized_org(client):
    http, _, _, _, _ = client
    response = http.get(
        "/api/tasks/assignees?organization_id=22222222-2222-4222-8222-222222222222"
    )
    assert response.status_code == 403


def test_employee_cannot_read_assignee_roster(client):
    http, state, _, _, _ = client
    state["context"] = AuthorizationContext(
        user_id="employee-1",
        roles=frozenset({"Employee"}),
        organization_ids=frozenset({"11111111-1111-4111-8111-111111111111"}),
        is_global_administrator=False,
    )
    response = http.get(
        "/api/tasks/assignees?organization_id=11111111-1111-4111-8111-111111111111"
    )
    assert response.status_code == 403


def test_administrator_can_read_assignee_roster_for_active_org(client):
    http, state, _, _, _ = client
    state["context"] = AuthorizationContext(
        user_id="admin-1",
        roles=frozenset({"Administrator"}),
        organization_ids=frozenset(),
        is_global_administrator=True,
    )
    response = http.get(
        "/api/tasks/assignees?organization_id=22222222-2222-4222-8222-222222222222"
    )
    assert response.status_code == 200
    assert response.json() == [{"user_id": "employee-2", "display_name": "employee-2"}]


def test_assignee_roster_rejects_invalid_organization_id(client):
    http, _, _, _, _ = client
    response = http.get("/api/tasks/assignees?organization_id=not-a-uuid")
    assert response.status_code == 400
