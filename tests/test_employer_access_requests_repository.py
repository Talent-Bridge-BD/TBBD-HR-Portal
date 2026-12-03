from types import SimpleNamespace
from uuid import UUID

import pytest

from repositories.employer_access_requests import (
    EmployerAccessRequestRepository,
)


class FakeCursor:
    def __init__(self, row):
        self.row = row
        self.executed_query = None
        self.executed_parameters = None

    def execute(self, query, *parameters):
        self.executed_query = query
        self.executed_parameters = parameters
        return self

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.fake_cursor = FakeCursor(row)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor


def make_row(request_id):
    return SimpleNamespace(
        id=request_id,
        company_name="Example Company",
        representative_name="Example Representative",
        email="employer@example.com",
        phone=None,
        country="Bangladesh",
        industry="Technology",
        requested_roles="Employer Manager",
        requirements=None,
        status="Approved",
        reviewed_by="administrator",
        reviewed_at=None,
        review_notes=None,
        created_at=None,
        updated_at=None,
    )


def make_repository(monkeypatch, row):
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )
    connection = FakeConnection(row)
    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )
    return repository, connection


def test_get_request_returns_serialized_record(monkeypatch):
    request_id = "12345678-1234-5678-1234-567812345678"
    repository, connection = make_repository(
        monkeypatch,
        make_row(UUID(request_id)),
    )

    result = repository.get_request(request_id)

    assert result["id"] == request_id
    assert result["company_name"] == "Example Company"
    assert result["status"] == "Approved"
    assert "FROM dbo.employer_access_requests" in (
        connection.fake_cursor.executed_query
    )
    assert "WHERE id = ?" in connection.fake_cursor.executed_query
    assert connection.fake_cursor.executed_parameters == (request_id,)


def test_get_request_returns_none_when_record_does_not_exist(monkeypatch):
    request_id = "12345678-1234-5678-1234-567812345678"
    repository, _ = make_repository(monkeypatch, None)

    assert repository.get_request(request_id) is None


def test_get_request_rejects_invalid_uuid_before_database_access(monkeypatch):
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )

    def unexpected_connection():
        pytest.fail("Database connection should not be opened")

    monkeypatch.setattr(
        repository,
        "_connection",
        unexpected_connection,
    )

    with pytest.raises(ValueError, match="Invalid request ID"):
        repository.get_request("not-a-valid-uuid")
