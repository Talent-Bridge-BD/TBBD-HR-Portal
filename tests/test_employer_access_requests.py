from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from repositories.employer_access_requests import (
    EmployerAccessRequestRepository,
)


def make_row(
    *,
    status="Pending",
    reviewed_by=None,
    review_notes=None,
):
    now = datetime.now(timezone.utc)

    return SimpleNamespace(
        id=uuid4(),
        company_name="Example Employer Ltd",
        representative_name="Test Representative",
        email="employer@example.com",
        phone="+8801700000000",
        country="Bangladesh",
        industry="Recruitment",
        requested_roles="Employer Manager",
        requirements="Five workers required",
        status=status,
        reviewed_by=reviewed_by,
        reviewed_at=now if reviewed_by else None,
        review_notes=review_notes,
        created_at=now,
        updated_at=now,
    )


class FakeCursor:
    def __init__(self, *, one=None, many=None):
        self.one = one
        self.many = list(many or [])
        self.statements = []

    def execute(self, query, *parameters):
        self.statements.append((query, parameters))
        return self

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def make_repository(monkeypatch, cursor):
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )
    connection = FakeConnection(cursor)

    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )

    return repository, connection


def test_create_request_persists_request_without_creating_organization(
    monkeypatch,
):
    row = make_row()
    cursor = FakeCursor(one=row)
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.create_request(
        company_name="Example Employer Ltd",
        representative_name="Test Representative",
        email="employer@example.com",
        phone="+8801700000000",
        country="Bangladesh",
        industry="Recruitment",
        requested_roles="Employer Manager",
        requirements="Five workers required",
    )

    assert result["id"] == str(row.id)
    assert result["status"] == "Pending"
    assert result["company_name"] == "Example Employer Ltd"

    query, parameters = cursor.statements[0]

    assert "INSERT INTO dbo.employer_access_requests" in query
    assert "INSERT INTO dbo.organizations" not in query
    assert len(parameters) == 8
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_create_request_fails_when_insert_returns_no_row(monkeypatch):
    cursor = FakeCursor(one=None)
    repository, connection = make_repository(monkeypatch, cursor)

    with pytest.raises(
        RuntimeError,
        match="Request was not returned after insertion",
    ):
        repository.create_request(
            company_name="Example Employer Ltd",
            representative_name="Test Representative",
            email="employer@example.com",
        )

    assert connection.commits == 1


def test_list_requests_returns_serialized_records(monkeypatch):
    row = make_row()
    cursor = FakeCursor(many=[row])
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.list_requests(
        status="Pending",
        limit=25,
    )

    assert len(result) == 1
    assert result[0]["id"] == str(row.id)
    assert result[0]["status"] == "Pending"

    query, parameters = cursor.statements[0]

    assert "FROM dbo.employer_access_requests" in query
    assert "WHERE status = ?" in query
    assert parameters == (25, "Pending")
    assert connection.commits == 0


def test_list_requests_rejects_invalid_status():
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )

    with pytest.raises(ValueError, match="Invalid request status"):
        repository.list_requests(status="Unknown")


def test_list_requests_clamps_limit_to_supported_maximum(monkeypatch):
    cursor = FakeCursor(many=[])
    repository, _ = make_repository(monkeypatch, cursor)

    repository.list_requests(limit=1000)

    _, parameters = cursor.statements[0]
    assert parameters == (500,)


def test_get_request_returns_serialized_record(monkeypatch):
    row = make_row()
    cursor = FakeCursor(one=row)
    repository, _ = make_repository(monkeypatch, cursor)

    result = repository.get_request(str(row.id))

    assert result is not None
    assert result["id"] == str(row.id)
    assert result["email"] == "employer@example.com"

    query, parameters = cursor.statements[0]

    assert "FROM dbo.employer_access_requests" in query
    assert "WHERE id = ?" in query
    assert parameters == (str(row.id),)


def test_get_request_returns_none_when_not_found(monkeypatch):
    cursor = FakeCursor(one=None)
    repository, _ = make_repository(monkeypatch, cursor)

    assert repository.get_request(str(uuid4())) is None


def test_get_request_rejects_invalid_request_id():
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )

    with pytest.raises(ValueError, match="Invalid request ID"):
        repository.get_request("not-a-valid-uuid")


def test_review_request_updates_pending_request_without_creating_organization(
    monkeypatch,
):
    row = make_row(
        status="Approved",
        reviewed_by="admin@example.com",
        review_notes="Company details verified",
    )
    cursor = FakeCursor(one=row)
    repository, connection = make_repository(monkeypatch, cursor)
    request_id = str(uuid4())

    result = repository.review_request(
        request_id,
        status="Approved",
        reviewed_by="admin@example.com",
        review_notes="Company details verified",
    )

    assert result["status"] == "Approved"
    assert result["reviewed_by"] == "admin@example.com"
    assert result["review_notes"] == "Company details verified"

    query, parameters = cursor.statements[0]

    assert "UPDATE dbo.employer_access_requests" in query
    assert "WHERE id = ? AND status = N'Pending'" in query
    assert "INSERT INTO dbo.organizations" not in query
    assert parameters == (
        "Approved",
        "admin@example.com",
        "Company details verified",
        request_id,
    )
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_review_request_rejection_does_not_create_organization(monkeypatch):
    row = make_row(
        status="Rejected",
        reviewed_by="admin@example.com",
    )
    cursor = FakeCursor(one=row)
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.review_request(
        str(uuid4()),
        status="Rejected",
        reviewed_by="admin@example.com",
    )

    assert result["status"] == "Rejected"

    query, _ = cursor.statements[0]

    assert "UPDATE dbo.employer_access_requests" in query
    assert "INSERT INTO dbo.organizations" not in query
    assert connection.commits == 1


def test_review_request_rolls_back_when_pending_request_not_found(
    monkeypatch,
):
    cursor = FakeCursor(one=None)
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.review_request(
        str(uuid4()),
        status="Approved",
        reviewed_by="admin@example.com",
    )

    assert result is None
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_review_request_rejects_invalid_status():
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )

    with pytest.raises(
        ValueError,
        match="Review status must be Approved or Rejected",
    ):
        repository.review_request(
            str(uuid4()),
            status="approved",
            reviewed_by="admin@example.com",
        )


def test_review_request_rejects_invalid_request_id():
    repository = EmployerAccessRequestRepository.__new__(
        EmployerAccessRequestRepository
    )

    with pytest.raises(ValueError, match="Invalid request ID"):
        repository.review_request(
            "not-a-valid-uuid",
            status="Approved",
            reviewed_by="admin@example.com",
        )
