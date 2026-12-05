from types import SimpleNamespace

import pytest

from repositories.candidate_education import (
    InMemoryCandidateEducationRepository,
    SqlCandidateEducationRepository,
)


def make_row(**overrides):
    values = {
        "id": "education-001",
        "degree_qualification": "Bachelor",
        "institution": "Test University",
        "field_of_study": "Computer Science",
        "passing_year": 2022,
        "result_gpa": "3.75",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class FakeCursor:
    def __init__(self, rows=None, rowcount=1):
        self.rows = list(rows or [])
        self.rowcount = rowcount
        self.calls = []

    def execute(self, sql, *params):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True


def make_repository(monkeypatch, cursor):
    repository = SqlCandidateEducationRepository.__new__(
        SqlCandidateEducationRepository
    )
    connection = FakeConnection(cursor)
    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: connection,
    )
    return repository, connection


def test_empty_education_has_current_api_fields():
    education = SqlCandidateEducationRepository.empty_education()

    assert education == {
        "highest_education": "",
        "institution_name": "",
        "field_of_study": "",
        "passing_year": "",
        "gpa_result": "",
    }


def test_row_mapping_uses_current_api_field_names():
    education = SqlCandidateEducationRepository._map_row(make_row())

    assert education == {
        "highest_education": "Bachelor",
        "institution_name": "Test University",
        "field_of_study": "Computer Science",
        "passing_year": "2022",
        "gpa_result": "3.75",
    }


def test_row_mapping_handles_null_values():
    education = SqlCandidateEducationRepository._map_row(
        make_row(
            degree_qualification=None,
            institution=None,
            field_of_study=None,
            passing_year=None,
            result_gpa=None,
        )
    )

    assert education == {
        "highest_education": "",
        "institution_name": "",
        "field_of_study": "",
        "passing_year": "",
        "gpa_result": "",
    }


def test_get_education_scopes_query_to_candidate_identity(monkeypatch):
    cursor = FakeCursor(rows=[make_row()])
    repository, _ = make_repository(monkeypatch, cursor)

    result = repository.get_education("entra-candidate-001")

    sql, params = cursor.calls[0]

    assert "FROM dbo.candidate_education AS e" in sql
    assert "INNER JOIN dbo.candidates AS c" in sql
    assert "WHERE c.entra_object_id = ?" in sql
    assert params == ("entra-candidate-001",)
    assert result["highest_education"] == "Bachelor"
    assert result["institution_name"] == "Test University"


def test_get_education_returns_empty_profile_when_no_record_exists(
    monkeypatch,
):
    cursor = FakeCursor(rows=[])
    repository, _ = make_repository(monkeypatch, cursor)

    result = repository.get_education("candidate-without-education")

    assert result == repository.empty_education()


def test_save_education_updates_existing_record(monkeypatch):
    cursor = FakeCursor(
        rows=[SimpleNamespace(candidate_id="candidate-db-id", education_id="education-existing")]
    )
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.save_education(
        "entra-candidate-001",
        {
            "highest_education": " Master ",
            "institution_name": " Test University ",
            "field_of_study": " Data Science ",
            "passing_year": "2024",
            "gpa_result": "3.90",
        },
    )

    assert len(cursor.calls) == 2

    select_sql, select_params = cursor.calls[0]
    update_sql, update_params = cursor.calls[1]

    assert "WHERE c.entra_object_id = ?" in select_sql
    assert "UPDLOCK, HOLDLOCK" in select_sql
    assert "e.id DESC" in select_sql
    assert select_params == ("entra-candidate-001",)
    assert "UPDATE dbo.candidate_education" in update_sql
    assert update_params == (
        "Master",
        "Test University",
        "Data Science",
        2024,
        "3.90",
        "education-existing",
        "candidate-db-id",
    )
    assert connection.committed
    assert result == {
        "highest_education": "Master",
        "institution_name": "Test University",
        "field_of_study": "Data Science",
        "passing_year": "2024",
        "gpa_result": "3.90",
    }


def test_save_education_inserts_when_no_record_exists(monkeypatch):
    cursor = FakeCursor(
        rows=[SimpleNamespace(candidate_id="candidate-db-id", education_id=None)],
        rowcount=1,
    )
    repository, connection = make_repository(monkeypatch, cursor)

    result = repository.save_education(
        "entra-candidate-001",
        {
            "highest_education": "Bachelor",
            "institution_name": "University",
            "field_of_study": "Engineering",
            "passing_year": "2022",
            "gpa_result": "3.50",
        },
    )

    assert len(cursor.calls) == 2

    select_sql, select_params = cursor.calls[0]
    insert_sql, insert_params = cursor.calls[1]

    assert "WHERE c.entra_object_id = ?" in select_sql
    assert "UPDLOCK, HOLDLOCK" in select_sql
    assert "e.id DESC" in select_sql
    assert select_params == ("entra-candidate-001",)
    assert "INSERT INTO dbo.candidate_education" in insert_sql
    assert "VALUES (?, ?, ?, ?, ?, ?" in insert_sql
    assert insert_params == (
        "candidate-db-id",
        "Bachelor",
        "University",
        "Engineering",
        2022,
        "3.50",
    )
    assert connection.committed
    assert result["passing_year"] == "2022"


def test_save_education_rejects_insert_when_candidate_is_missing(
    monkeypatch,
):
    cursor = FakeCursor(rows=[], rowcount=0)
    repository, connection = make_repository(monkeypatch, cursor)

    with pytest.raises(ValueError, match="Candidate record was not found"):
        repository.save_education(
            "missing-candidate",
            {"highest_education": "Bachelor"},
        )

    assert not connection.committed


@pytest.mark.parametrize(
    "passing_year",
    ["not-a-year", "1949", "2101"],
)
def test_sql_repository_rejects_invalid_passing_year(passing_year):
    repository = SqlCandidateEducationRepository.__new__(
        SqlCandidateEducationRepository
    )

    with pytest.raises(ValueError):
        repository.save_education(
            "candidate-001",
            {"passing_year": passing_year},
        )


def test_in_memory_repository_saves_and_reads_candidate_education():
    repository = InMemoryCandidateEducationRepository()

    saved = repository.save_education(
        "candidate-001",
        {
            "highest_education": " Bachelor ",
            "institution_name": " University ",
            "field_of_study": " Computer Science ",
            "passing_year": "2023",
            "gpa_result": "3.80",
        },
    )

    assert saved == {
        "highest_education": "Bachelor",
        "institution_name": "University",
        "field_of_study": "Computer Science",
        "passing_year": "2023",
        "gpa_result": "3.80",
    }
    assert repository.get_education("candidate-001") == saved
    assert repository.get_education("another-candidate") == (
        repository.empty_education()
    )


@pytest.mark.parametrize(
    "passing_year",
    ["not-a-year", "1949", "2101"],
)
def test_in_memory_repository_rejects_invalid_passing_year(passing_year):
    repository = InMemoryCandidateEducationRepository()

    with pytest.raises(ValueError):
        repository.save_education(
            "candidate-001",
            {"passing_year": passing_year},
        )
