import pytest

from models.task import Task, TaskPriority, TaskStatus
from services.task_management import (
    task_to_dict,
    validate_status_transition,
    validate_task_creation,
)


def test_task_defaults():
    task = Task(
        id="task-001",
        organization_id="org-001",
        title="Prepare onboarding documents",
        description="Prepare the employee onboarding documents.",
        assigned_to_user_id="employee-001",
        assigned_by_user_id="hr-001",
    )

    assert task.status == TaskStatus.PENDING
    assert task.priority == TaskPriority.NORMAL
    assert task.due_at is None


def test_task_creation_requires_identity_and_organization():
    with pytest.raises(ValueError, match="organization_id is required"):
        validate_task_creation(
            organization_id=" ",
            title="Prepare documents",
            assigned_to_user_id="employee-001",
            assigned_by_user_id="hr-001",
        )


def test_task_creation_rejects_empty_assignee():
    with pytest.raises(ValueError, match="assigned_to_user_id is required"):
        validate_task_creation(
            organization_id="org-001",
            title="Prepare documents",
            assigned_to_user_id=" ",
            assigned_by_user_id="hr-001",
        )


def test_task_creation_rejects_title_over_200_characters():
    with pytest.raises(ValueError, match="200 characters"):
        validate_task_creation(
            organization_id="org-001",
            title="T" * 201,
            assigned_to_user_id="employee-001",
            assigned_by_user_id="hr-001",
        )


def test_pending_task_can_move_to_in_progress():
    validate_status_transition(
        TaskStatus.PENDING,
        TaskStatus.IN_PROGRESS,
    )


def test_in_progress_task_can_be_completed():
    validate_status_transition(
        TaskStatus.IN_PROGRESS,
        TaskStatus.COMPLETED,
    )


def test_completed_task_cannot_be_reopened():
    with pytest.raises(ValueError, match="not allowed"):
        validate_status_transition(
            TaskStatus.COMPLETED,
            TaskStatus.IN_PROGRESS,
        )


def test_cancelled_task_cannot_be_reopened():
    with pytest.raises(ValueError, match="not allowed"):
        validate_status_transition(
            TaskStatus.CANCELLED,
            TaskStatus.PENDING,
        )


def test_task_serialization_uses_api_field_names():
    task = Task(
        id="task-001",
        organization_id="org-001",
        title="Prepare documents",
        description="Prepare the documents.",
        assigned_to_user_id="employee-001",
        assigned_by_user_id="hr-001",
    )

    result = task_to_dict(task)

    assert result["id"] == "task-001"
    assert result["status"] == "pending"
    assert result["priority"] == "normal"
    assert result["assigned_to_user_id"] == "employee-001"
