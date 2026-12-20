from __future__ import annotations

import os
import struct
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone

import pyodbc
from azure.identity import AzureCliCredential, DefaultAzureCredential

from models.task import Task, TaskPriority, TaskStatus


class TaskRepository(ABC):
    @abstractmethod
    def create(self, task: Task) -> Task: ...

    @abstractmethod
    def get(self, task_id: str) -> Task | None: ...

    @abstractmethod
    def list_for_assignee(self, user_id: str) -> list[Task]: ...

    @abstractmethod
    def list_for_organizations(self, organization_ids: set[str]) -> list[Task]: ...

    @abstractmethod
    def update_status(
        self, task_id: str, expected_status: TaskStatus, status: TaskStatus,
        updated_at: datetime, completed_at: datetime | None,
    ) -> Task | None: ...


class InMemoryTaskRepository(TaskRepository):
    """Test/local implementation; it never connects to Azure SQL."""

    def __init__(self):
        self._tasks: dict[str, Task] = {}

    def create(self, task: Task) -> Task:
        if task.id in self._tasks:
            raise ValueError("Task already exists")
        self._tasks[task.id] = task
        return task

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def list_for_assignee(self, user_id: str) -> list[Task]:
        return sorted(
            (t for t in self._tasks.values()
             if t.assigned_to_user_id.casefold() == user_id.casefold()),
            key=lambda t: (
                t.due_at is None,
                t.due_at.isoformat() if t.due_at else "9999",
                t.created_at.isoformat() if t.created_at else "",
            ),
        )

    def list_for_organizations(self, organization_ids: set[str]) -> list[Task]:
        return sorted(
            (t for t in self._tasks.values()
             if t.organization_id.casefold() in {value.casefold() for value in organization_ids}),
            key=lambda t: t.created_at.isoformat() if t.created_at else "",
            reverse=True,
        )

    def update_status(
        self, task_id: str, expected_status: TaskStatus, status: TaskStatus,
        updated_at: datetime, completed_at: datetime | None,
    ) -> Task | None:
        current = self._tasks.get(task_id)
        if current is None or current.status != expected_status:
            return None
        updated = Task(
            id=current.id,
            organization_id=current.organization_id,
            title=current.title,
            description=current.description,
            assigned_to_user_id=current.assigned_to_user_id,
            assigned_by_user_id=current.assigned_by_user_id,
            status=status,
            priority=current.priority,
            due_at=current.due_at,
            created_at=current.created_at,
            updated_at=updated_at,
            completed_at=completed_at,
        )
        self._tasks[task_id] = updated
        return updated


class SqlTaskRepository(TaskRepository):
    SQL_ACCESS_TOKEN_ATTRIBUTE = 1256
    SQL_SCOPE = "https://database.windows.net/.default"

    def __init__(self, server: str | None = None, database: str | None = None):
        self.server = server or os.environ.get(
            "SQL_SERVER", "tbbd-sql-sea.database.windows.net"
        )
        self.database = database or os.environ.get("SQL_DATABASE", "tbbd-hr-db")
        self.credential = (
            DefaultAzureCredential()
            if os.environ.get("WEBSITE_SITE_NAME")
            else AzureCliCredential()
        )

    def _connection(self):
        token = self.credential.get_token(self.SQL_SCOPE).token
        token_bytes = token.encode("utf-16-le")
        token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)
        connection_string = (
            "DRIVER={ODBC Driver 18 for SQL Server};"
            f"SERVER={self.server},1433;DATABASE={self.database};"
            "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30;"
        )
        return pyodbc.connect(
            connection_string,
            attrs_before={self.SQL_ACCESS_TOKEN_ATTRIBUTE: token_struct},
        )

    @staticmethod
    def _map(row) -> Task:
        return Task(
            id=str(row.id),
            organization_id=str(row.organization_id),
            title=row.title,
            description=row.description or "",
            assigned_to_user_id=row.assigned_to_user_id,
            assigned_by_user_id=row.assigned_by_user_id,
            status=TaskStatus(row.status),
            priority=TaskPriority(row.priority),
            due_at=row.due_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
            completed_at=row.completed_at,
        )

    def create(self, task: Task) -> Task:
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT INTO dbo.employee_tasks (
                    id, organization_id, title, description,
                    assigned_to_user_id, assigned_by_user_id,
                    status, priority, due_at, created_at, updated_at
                )
                OUTPUT
                    CONVERT(nvarchar(36), INSERTED.id) AS id,
                    CONVERT(nvarchar(36), INSERTED.organization_id) AS organization_id,
                    INSERTED.title, INSERTED.description,
                    INSERTED.assigned_to_user_id, INSERTED.assigned_by_user_id,
                    INSERTED.status, INSERTED.priority, INSERTED.due_at,
                    INSERTED.created_at, INSERTED.updated_at, INSERTED.completed_at
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                task.id, task.organization_id, task.title, task.description,
                task.assigned_to_user_id, task.assigned_by_user_id,
                task.status.value, task.priority.value, task.due_at,
                task.created_at, task.updated_at,
            )
            row = cursor.fetchone()
            connection.commit()
        return self._map(row)

    def get(self, task_id: str) -> Task | None:
        try:
            parsed_id = str(uuid.UUID(task_id))
        except (ValueError, TypeError, AttributeError):
            return None
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT CONVERT(nvarchar(36), id) AS id,
                       CONVERT(nvarchar(36), organization_id) AS organization_id,
                       title, description, assigned_to_user_id, assigned_by_user_id,
                       status, priority, due_at, created_at, updated_at, completed_at
                FROM dbo.employee_tasks WHERE id = ?
                """,
                parsed_id,
            )
            row = cursor.fetchone()
        return self._map(row) if row else None

    def list_for_assignee(self, user_id: str) -> list[Task]:
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT CONVERT(nvarchar(36), id) AS id,
                       CONVERT(nvarchar(36), organization_id) AS organization_id,
                       title, description, assigned_to_user_id, assigned_by_user_id,
                       status, priority, due_at, created_at, updated_at, completed_at
                FROM dbo.employee_tasks
                WHERE assigned_to_user_id = ?
                ORDER BY CASE WHEN due_at IS NULL THEN 1 ELSE 0 END, due_at, created_at DESC
                """,
                user_id,
            )
            return [self._map(row) for row in cursor.fetchall()]

    def list_for_organizations(self, organization_ids: set[str]) -> list[Task]:
        if not organization_ids:
            return []
        ids = sorted(organization_ids)
        placeholders = ", ".join("?" for _ in ids)
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                f"""
                SELECT CONVERT(nvarchar(36), id) AS id,
                       CONVERT(nvarchar(36), organization_id) AS organization_id,
                       title, description, assigned_to_user_id, assigned_by_user_id,
                       status, priority, due_at, created_at, updated_at, completed_at
                FROM dbo.employee_tasks
                WHERE organization_id IN ({placeholders})
                ORDER BY created_at DESC
                """,
                *ids,
            )
            return [self._map(row) for row in cursor.fetchall()]

    def update_status(
        self, task_id: str, expected_status: TaskStatus, status: TaskStatus,
        updated_at: datetime, completed_at: datetime | None,
    ) -> Task | None:
        try:
            parsed_id = str(uuid.UUID(task_id))
        except (ValueError, TypeError, AttributeError):
            return None
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                UPDATE dbo.employee_tasks
                SET status = ?, updated_at = ?, completed_at = ?
                OUTPUT CONVERT(nvarchar(36), INSERTED.id) AS id,
                       CONVERT(nvarchar(36), INSERTED.organization_id) AS organization_id,
                       INSERTED.title, INSERTED.description,
                       INSERTED.assigned_to_user_id, INSERTED.assigned_by_user_id,
                       INSERTED.status, INSERTED.priority, INSERTED.due_at,
                       INSERTED.created_at, INSERTED.updated_at, INSERTED.completed_at
                WHERE id = ? AND status = ?
                """,
                status.value, updated_at, completed_at, parsed_id,
                expected_status.value,
            )
            row = cursor.fetchone()
            connection.commit()
        return self._map(row) if row else None
