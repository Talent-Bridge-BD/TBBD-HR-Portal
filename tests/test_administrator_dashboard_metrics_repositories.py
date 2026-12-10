from types import SimpleNamespace

from repositories.administrator_notifications import (
    AdministratorNotificationRepository,
)
from repositories.audit_logs import AuditLogRepository


class FakeCursor:
    def __init__(self, one=None, many=None):
        self.one = one
        self.many = many or []
        self.query = None
        self.params = None

    def execute(self, query, *params):
        self.query = query
        self.params = params
        return self

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


def repository_with_fake_connection(repository_class, monkeypatch, cursor):
    repository = object.__new__(repository_class)
    connection = FakeConnection(cursor)
    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )
    return repository, cursor


def test_count_templates_returns_database_count(monkeypatch):
    repository, cursor = repository_with_fake_connection(
        AdministratorNotificationRepository,
        monkeypatch,
        FakeCursor(one=(4,)),
    )

    assert repository.count_templates() == 4
    assert "COUNT(*)" in cursor.query
    assert "dbo.notification_templates" in cursor.query


def test_count_templates_returns_zero_for_empty_table(monkeypatch):
    repository, _ = repository_with_fake_connection(
        AdministratorNotificationRepository,
        monkeypatch,
        FakeCursor(one=(0,)),
    )

    assert repository.count_templates() == 0


def test_delivery_status_counts_use_30_day_window(monkeypatch):
    cursor = FakeCursor(
        many=[
            SimpleNamespace(delivery_status="SENT", delivery_count=8),
            SimpleNamespace(delivery_status="FAILED", delivery_count=2),
            SimpleNamespace(delivery_status="PENDING", delivery_count=1),
            SimpleNamespace(delivery_status="UNKNOWN", delivery_count=4),
        ]
    )
    repository, cursor = repository_with_fake_connection(
        AdministratorNotificationRepository,
        monkeypatch,
        cursor,
    )

    result = repository.get_delivery_status_counts(days=30)

    assert result == {
        "sent": 8,
        "failed": 2,
        "pending": 1,
        "total": 15,
    }
    assert cursor.params == (-30,)
    assert "dbo.notification_delivery_logs" in cursor.query
    assert "created_at >= DATEADD" in cursor.query


def test_delivery_status_counts_return_zeros_when_empty(monkeypatch):
    repository, _ = repository_with_fake_connection(
        AdministratorNotificationRepository,
        monkeypatch,
        FakeCursor(many=[]),
    )

    assert repository.get_delivery_status_counts(days=30) == {
        "sent": 0,
        "failed": 0,
        "pending": 0,
        "total": 0,
    }


def test_recent_activity_counts_use_30_day_window(monkeypatch):
    cursor = FakeCursor(
        one=SimpleNamespace(
            total_actions=15,
            failed_events=3,
        )
    )
    repository, cursor = repository_with_fake_connection(
        AuditLogRepository,
        monkeypatch,
        cursor,
    )

    result = repository.get_recent_activity_counts(days=30)

    assert result == {
        "recentActions": 15,
        "failedEvents": 3,
    }
    assert cursor.params == (-30,)
    assert "dbo.audit_logs" in cursor.query
    assert "created_at >= DATEADD" in cursor.query
    assert "status = 'failure'" in cursor.query


def test_recent_activity_counts_return_zeros_when_empty(monkeypatch):
    cursor = FakeCursor(
        one=SimpleNamespace(
            total_actions=0,
            failed_events=0,
        )
    )
    repository, _ = repository_with_fake_connection(
        AuditLogRepository,
        monkeypatch,
        cursor,
    )

    assert repository.get_recent_activity_counts(days=30) == {
        "recentActions": 0,
        "failedEvents": 0,
    }
