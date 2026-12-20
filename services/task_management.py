from models.task import Task, TaskStatus


ALLOWED_STATUS_TRANSITIONS = {
    TaskStatus.PENDING: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.IN_PROGRESS: {
        TaskStatus.PENDING,
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.COMPLETED: set(),
    TaskStatus.CANCELLED: set(),
}


def validate_task_creation(
    *,
    organization_id: str,
    title: str,
    assigned_to_user_id: str,
    assigned_by_user_id: str,
) -> None:
    required = {
        "organization_id": organization_id,
        "title": title,
        "assigned_to_user_id": assigned_to_user_id,
        "assigned_by_user_id": assigned_by_user_id,
    }
    for field, value in required.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} is required")

    if len(title.strip()) > 200:
        raise ValueError("Task title cannot exceed 200 characters")


def validate_status_transition(
    current_status: TaskStatus,
    new_status: TaskStatus,
) -> None:
    if current_status == new_status:
        return

    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status)
    if allowed is None or new_status not in allowed:
        raise ValueError(
            f"Status transition from {current_status.value} "
            f"to {new_status.value} is not allowed"
        )


def task_to_dict(task: Task) -> dict:
    return {
        "id": task.id,
        "organization_id": task.organization_id,
        "title": task.title,
        "description": task.description,
        "assigned_to_user_id": task.assigned_to_user_id,
        "assigned_by_user_id": task.assigned_by_user_id,
        "status": task.status.value,
        "priority": task.priority.value,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        "completed_at": (
            task.completed_at.isoformat() if task.completed_at else None
        ),
    }
