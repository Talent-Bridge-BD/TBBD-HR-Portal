from contextlib import contextmanager
from types import SimpleNamespace

from repositories.notifications import SqlNotificationRepository


class FakeCursor:
    def __init__(self, row=None):
        self.row = row
        self.executed_sql = None
        self.executed_parameters = None

    def execute(self, sql, *parameters):
        self.executed_sql = sql
        self.executed_parameters = parameters
        return self

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row=None):
        self.fake_cursor = FakeCursor(row)
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def make_row():
    return SimpleNamespace(
        id="notification-001",
        candidate_id=None,
        recipient_user_id="user-001",
        recipient_type="hr",
        organization_id="org-001",
        application_id=None,
        type="WORKPLACE",
        event_type="POLICY_UPDATE",
        title="Policy update",
        message="A policy was updated.",
        is_read=True,
        related_entity_type=None,
        related_entity_id=None,
        created_at=None,
        read_at=None,
    )


def make_repository(monkeypatch, connection):
    repository = SqlNotificationRepository(
        server="not-used",
        database="not-used",
    )
    connection_calls = []

    @contextmanager
    def fake_connection():
        connection_calls.append(True)
        yield connection

    monkeypatch.setattr(repository, "_connection", fake_connection)
    return repository, connection_calls


def test_mark_read_without_organization_scope(monkeypatch):
    connection = FakeConnection(make_row())
    repository, connection_calls = make_repository(
        monkeypatch, connection
    )

    result = repository.mark_read(
        notification_id="notification-001",
        recipient_user_id="user-001",
    )

    assert len(connection_calls) == 1
    assert "AND recipient_user_id = ?" in (
        connection.fake_cursor.executed_sql
    )
    assert "organization_id IN" not in (
        connection.fake_cursor.executed_sql
    )
    assert connection.fake_cursor.executed_parameters == (
        "notification-001",
        "user-001",
    )
    assert connection.committed is True
    assert connection.rolled_back is False
    assert result["id"] == "notification-001"
    assert result["recipient_user_id"] == "user-001"


def test_mark_read_applies_sorted_organization_scope(monkeypatch):
    connection = FakeConnection(make_row())
    repository, connection_calls = make_repository(
        monkeypatch, connection
    )

    result = repository.mark_read(
        notification_id="notification-001",
        recipient_user_id="user-001",
        organization_ids={"org-b", "org-a"},
    )

    sql = connection.fake_cursor.executed_sql
    assert len(connection_calls) == 1
    assert "organization_id IS NULL" in sql
    assert "organization_id IN (?, ?)" in sql
    assert connection.fake_cursor.executed_parameters == (
        "notification-001",
        "user-001",
        "org-a",
        "org-b",
    )
    assert result["id"] == "notification-001"
    assert connection.committed is True


def test_mark_read_with_empty_organization_scope_skips_database(
    monkeypatch,
):
    connection = FakeConnection()
    repository, connection_calls = make_repository(
        monkeypatch, connection
    )

    result = repository.mark_read(
        notification_id="notification-001",
        recipient_user_id="user-001",
        organization_ids=set(),
    )

    assert result is None
    assert connection_calls == []
    assert connection.committed is False
    assert connection.rolled_back is False


def test_mark_read_rolls_back_when_notification_is_not_found(
    monkeypatch,
):
    connection = FakeConnection(row=None)
    repository, _ = make_repository(monkeypatch, connection)

    result = repository.mark_read(
        notification_id="missing-notification",
        recipient_user_id="user-001",
        organization_ids={"org-001"},
    )

    assert result is None
    assert connection.committed is False
    assert connection.rolled_back is True


def test_mark_read_commits_and_maps_returned_notification(
    monkeypatch,
):
    connection = FakeConnection(make_row())
    repository, _ = make_repository(monkeypatch, connection)

    result = repository.mark_read(
        notification_id="notification-001",
        recipient_user_id="user-001",
        organization_ids={"org-001"},
    )

    assert result == {
        "id": "notification-001",
        "candidate_id": None,
        "recipient_user_id": "user-001",
        "recipient_type": "hr",
        "organization_id": "org-001",
        "application_id": None,
        "type": "WORKPLACE",
        "event_type": "POLICY_UPDATE",
        "title": "Policy update",
        "message": "A policy was updated.",
        "is_read": True,
        "related_entity_type": None,
        "related_entity_id": None,
        "created_at": None,
        "read_at": None,
    }
    assert connection.committed is True
    assert connection.rolled_back is False
