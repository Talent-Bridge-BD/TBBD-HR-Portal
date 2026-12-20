from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from models.task import Task, TaskPriority, TaskStatus
from repositories.tasks import SqlTaskRepository


ORG_ID = "11111111-1111-4111-8111-111111111111"
TASK_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
NOW = datetime(2026, 12, 20, 10, 0, 0)


def make_row(**overrides):
    values = {
        "id": TASK_ID,
        "organization_id": ORG_ID,
        "title": "Prepare induction",
        "description": "Prepare materials",
        "assigned_to_user_id": "employee-1",
        "assigned_by_user_id": "hr-1",
        "status": "pending",
        "priority": "normal",
        "due_at": None,
        "created_at": NOW,
        "updated_at": NOW,
        "completed_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_repository(fetchone=None, fetchall=None, execute_error=None):
    connection = MagicMock()
    connection.__enter__.return_value = connection
    cursor = connection.cursor.return_value
    cursor.fetchone.return_value = fetchone
    cursor.fetchall.return_value = fetchall or []
    if execute_error is not None:
        cursor.execute.side_effect = execute_error

    repository = SqlTaskRepository.__new__(SqlTaskRepository)
    repository._connection = lambda: connection
    return repository, connection, cursor


def make_task():
    return Task(
        id=TASK_ID,
        organization_id=ORG_ID,
        title="Prepare induction",
        description="Prepare materials",
        assigned_to_user_id="employee-1",
        assigned_by_user_id="hr-1",
        status=TaskStatus.PENDING,
        priority=TaskPriority.NORMAL,
        created_at=NOW,
        updated_at=NOW,
    )


def test_sql_create_binds_insert_parameters_and_commits():
    repository, connection, cursor = make_repository(fetchone=make_row())
    result = repository.create(make_task())

    assert result.id == TASK_ID
    call = cursor.execute.call_args
    assert "INSERT INTO dbo.employee_tasks" in call.args[0]
    assert "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)" in call.args[0]
    assert call.args[1:] == (
        TASK_ID, ORG_ID, "Prepare induction", "Prepare materials",
        "employee-1", "hr-1", "pending", "normal", None, NOW, NOW,
    )
    connection.commit.assert_called_once()


def test_sql_get_binds_task_id_and_maps_row():
    repository, _, cursor = make_repository(fetchone=make_row())
    result = repository.get(TASK_ID)

    assert result.id == TASK_ID
    assert result.assigned_to_user_id == "employee-1"
    assert "WHERE id = ?" in cursor.execute.call_args.args[0]
    assert cursor.execute.call_args.args[1:] == (TASK_ID,)


def test_sql_get_invalid_uuid_returns_none_without_connection():
    repository = SqlTaskRepository.__new__(SqlTaskRepository)
    repository._connection = MagicMock()

    assert repository.get("not-a-uuid") is None
    repository._connection.assert_not_called()


def test_sql_list_for_assignee_binds_user_id():
    repository, _, cursor = make_repository(fetchall=[make_row()])
    result = repository.list_for_assignee("employee-1")

    assert len(result) == 1
    assert result[0].assigned_to_user_id == "employee-1"
    assert "WHERE assigned_to_user_id = ?" in cursor.execute.call_args.args[0]
    assert cursor.execute.call_args.args[1:] == ("employee-1",)


def test_sql_list_for_organizations_binds_sorted_ids():
    org_two = "22222222-2222-4222-8222-222222222222"
    repository, _, cursor = make_repository(fetchall=[make_row()])
    result = repository.list_for_organizations({org_two, ORG_ID})

    assert len(result) == 1
    sql = cursor.execute.call_args.args[0]
    assert "WHERE organization_id IN (?, ?)" in sql
    assert cursor.execute.call_args.args[1:] == tuple(sorted({org_two, ORG_ID}))


def test_sql_list_for_empty_organizations_does_not_connect():
    repository = SqlTaskRepository.__new__(SqlTaskRepository)
    repository._connection = MagicMock()

    assert repository.list_for_organizations(set()) == []
    repository._connection.assert_not_called()


def test_sql_update_status_binds_expected_status_and_commits():
    updated = make_row(status="in_progress")
    repository, connection, cursor = make_repository(fetchone=updated)
    updated_at = datetime(2026, 12, 20, 11, 0, 0)

    result = repository.update_status(
        TASK_ID, TaskStatus.PENDING, TaskStatus.IN_PROGRESS,
        updated_at, None,
    )

    assert result.status == TaskStatus.IN_PROGRESS
    call = cursor.execute.call_args
    assert "WHERE id = ? AND status = ?" in call.args[0]
    assert call.args[1:] == (
        "in_progress", updated_at, None, TASK_ID, "pending",
    )
    connection.commit.assert_called_once()


def test_sql_update_stale_status_returns_none():
    repository, connection, cursor = make_repository(fetchone=None)
    result = repository.update_status(
        TASK_ID, TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED,
        NOW, NOW,
    )

    assert result is None
    assert cursor.execute.called
    connection.commit.assert_called_once()


def test_sql_repository_propagates_database_exceptions():
    repository, _, cursor = make_repository(
        execute_error=RuntimeError("database unavailable")
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        repository.get(TASK_ID)

    cursor.execute.assert_called_once()
