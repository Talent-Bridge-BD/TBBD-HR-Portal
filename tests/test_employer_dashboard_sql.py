from types import SimpleNamespace

import pytest

from repositories.employer_dashboard import SqlEmployerDashboardRepository
from services.authorization import AuthorizationContext


def test_sql_employer_dashboard_scopes_all_queries_to_selected_organization(
    monkeypatch,
):
    class FakeCursor:
        def __init__(self):
            self.executions = []
            self.fetchone_results = [
                (3,),
                (5,),
                (12,),
                (2,),
                SimpleNamespace(name="Test Organization"),
            ]

        def execute(self, query, *parameters):
            self.executions.append((query, parameters))
            return self

        def fetchone(self):
            return self.fetchone_results.pop(0)

        def fetchall(self):
            return [
                SimpleNamespace(status="Applied", status_count=5),
                SimpleNamespace(status="Interview", status_count=2),
            ]

    class FakeConnection:
        def __init__(self, cursor):
            self.fake_cursor = cursor

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

        def cursor(self):
            return self.fake_cursor

    cursor = FakeCursor()
    repository = SqlEmployerDashboardRepository()
    monkeypatch.setattr(
        repository,
        "_connection",
        lambda: FakeConnection(cursor),
    )

    context = AuthorizationContext(
        user_id="user-001",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset({"org-001"}),
        is_global_administrator=False,
    )

    result = repository.get_dashboard(
        context=context,
        employer_name="Test Employer",
        organization_id="org-001",
    )

    assert len(cursor.executions) == 6

    for index, (query, parameters) in enumerate(cursor.executions):
        assert "CONVERT(uniqueidentifier, ?)" in query
        assert parameters == ("org-001",)

        if index < 5:
            assert "organization_id" in query
        else:
            assert "o.id" in query
            assert "dbo.organizations" in query

    assert result.employer_name == "Test Employer"
    assert result.organization_name == "Test Organization"
    assert result.stats.active_jobs == 3
    assert result.stats.new_applications == 5
    assert result.stats.candidates_pipeline == 12
    assert result.stats.interviews_upcoming == 2
    assert result.pipeline.applied == 5
    assert result.pipeline.interview == 2


def test_sql_employer_dashboard_rejects_missing_organization_id(monkeypatch):
    repository = SqlEmployerDashboardRepository()

    def unexpected_connection():
        raise AssertionError("Database connection must not be opened")

    monkeypatch.setattr(repository, "_connection", unexpected_connection)

    context = AuthorizationContext(
        user_id="user-001",
        roles=frozenset({"Employer Manager"}),
        organization_ids=frozenset({"org-001"}),
        is_global_administrator=False,
    )

    with pytest.raises(ValueError, match="selected organization is required"):
        repository.get_dashboard(
            context=context,
            employer_name="Test Employer",
            organization_id=" ",
        )
