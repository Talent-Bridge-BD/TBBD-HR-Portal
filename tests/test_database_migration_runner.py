import hashlib
import json
from pathlib import Path

import pytest

from scripts import db_migrate


def test_manifest_contains_unique_ids_and_files():
    entries = db_migrate.load_manifest()

    ids = [entry["id"] for entry in entries]
    filenames = [entry["file"] for entry in entries]

    assert len(ids) == len(set(ids))
    assert len(filenames) == len(set(filenames))


def test_legacy_migrations_are_not_approved():
    for entry in db_migrate.load_manifest():
        if entry["status"] == "legacy_unreconciled":
            # Check the manifest gate without parsing or executing
            # historical SQL. Some legacy files contain GO batches.
            with pytest.raises(db_migrate.MigrationError):
                db_migrate.require_approved(entry, "0" * 64, "tbbd-hr-db-integration")


def test_migration_approval_is_scoped_to_integration_database():
    entry = db_migrate.get_entry("011_candidate_full_address")
    sql, checksum = db_migrate.read_migration(entry)

    assert entry["status"] == "approved"
    assert entry["approved_database"] == "tbbd-hr-db-integration"

    db_migrate.require_approved(
        entry, checksum, "tbbd-hr-db-integration"
    )

    with pytest.raises(db_migrate.MigrationError):
        db_migrate.require_approved(
            entry, checksum, "tbbd-hr-db"
        )



def test_checksum_is_sha256():
    entry = db_migrate.get_entry("011_candidate_full_address")
    sql, checksum = db_migrate.read_migration(entry)

    assert checksum == hashlib.sha256(sql.encode("utf-8")).hexdigest()
    assert len(checksum) == 64


def test_checksum_mismatch_invalidates_approval():
    entry = {
        "id": "test_migration",
        "status": "approved",
        "approved_sha256": "0" * 64,
        "approved_database": "tbbd-hr-db-integration",
    }

    with pytest.raises(db_migrate.MigrationError):
        db_migrate.require_approved(entry, "1" * 64, "tbbd-hr-db-integration")


def test_go_batch_separator_is_rejected(tmp_path, monkeypatch):
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()

    sql_file = migration_dir / "test.sql"
    sql_file.write_text("SELECT 1;\nGO\nSELECT 2;", encoding="utf-8")

    monkeypatch.setattr(db_migrate, "MIGRATION_DIR", migration_dir)

    with pytest.raises(db_migrate.MigrationError, match="GO batch"):
        db_migrate.read_migration({"file": "test.sql"})


def test_unbalanced_transaction_is_rejected(tmp_path, monkeypatch):
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()

    sql_file = migration_dir / "test.sql"
    sql_file.write_text(
        "BEGIN TRANSACTION;\nALTER TABLE dbo.example ADD x INT;",
        encoding="utf-8",
    )

    monkeypatch.setattr(db_migrate, "MIGRATION_DIR", migration_dir)

    with pytest.raises(db_migrate.MigrationError, match="Unbalanced"):
        db_migrate.read_migration({"file": "test.sql"})


def test_dry_run_does_not_connect(monkeypatch, capsys):
    def fail_if_connected(*args, **kwargs):
        pytest.fail("Dry-run must not connect to a database.")

    monkeypatch.setattr(db_migrate, "connect_sql", fail_if_connected)

    assert db_migrate.main([
        "dry-run",
        "011_candidate_full_address",
    ]) == 0

    output = capsys.readouterr().out
    assert "DRY RUN ONLY" in output
    assert "full_address" in output


def test_list_does_not_connect(monkeypatch, capsys):
    def fail_if_connected(*args, **kwargs):
        pytest.fail("List must not connect to a database.")

    monkeypatch.setattr(db_migrate, "connect_sql", fail_if_connected)

    assert db_migrate.main(["list"]) == 0
    output = capsys.readouterr().out
    assert "approved" in output
    assert "011_candidate_full_address" in output


def test_database_confirmation_is_required():
    class Args:
        server = "tbbd-sql-sea.database.windows.net"
        database = "tbbd-hr-db"
        confirm_database = None

    with pytest.raises(db_migrate.MigrationError, match="confirmation"):
        db_migrate.require_confirmation(Args())


def test_database_confirmation_must_match():
    class Args:
        server = "tbbd-sql-sea.database.windows.net"
        database = "tbbd-hr-db"
        confirm_database = "another-database"

    with pytest.raises(db_migrate.MigrationError, match="mismatch"):
        db_migrate.require_confirmation(Args())


def test_runner_transaction_requires_one_active_committable_transaction():
    class FakeCursor:
        def __init__(self):
            self.statement = None

        def execute(self, statement):
            self.statement = statement
            return self

        def fetchone(self):
            return (1, 1)

    cursor = FakeCursor()
    db_migrate.ensure_runner_transaction(cursor)
    assert cursor.statement == "SELECT @@TRANCOUNT, XACT_STATE()"


@pytest.mark.parametrize(
    "state",
    [None, (0, 0), (2, 1), (1, -1)],
)
def test_runner_transaction_rejects_invalid_transaction_state(state):
    class FakeCursor:
        def execute(self, statement):
            return self

        def fetchone(self):
            return state

    with pytest.raises(db_migrate.MigrationError):
        db_migrate.ensure_runner_transaction(FakeCursor())


def test_approved_migration_is_bound_to_target_database():
    entry = {
        "id": "test_migration",
        "status": "approved",
        "approved_sha256": "a" * 64,
        "approved_database": "tbbd-hr-db-integration",
    }

    db_migrate.require_approved(
        entry, "a" * 64, "tbbd-hr-db-integration"
    )

    with pytest.raises(db_migrate.MigrationError):
        db_migrate.require_approved(
            entry, "a" * 64, "tbbd-hr-db"
        )

    unscoped = dict(entry)
    unscoped.pop("approved_database")

    with pytest.raises(db_migrate.MigrationError):
        db_migrate.require_approved(
            unscoped, "a" * 64, "tbbd-hr-db-integration"
        )


def test_validate_ledger_rejects_missing_or_incompatible_columns():
    class FakeCursor:
        def __init__(self):
            self.calls = 0

        def execute(self, _statement):
            self.calls += 1
            return self

        def fetchall(self):
            if self.calls == 1:
                return [
                    ("migration_id", "nvarchar", 400, 0, False),
                    ("filename", "nvarchar", 520, 0, False),
                    ("checksum_sha256", "char", 64, 0, False),
                    ("applied_at_utc", "datetime2", 8, 7, False),
                    ("applied_by", "nvarchar", 512, 0, False),
                    ("database_name", "nvarchar", 256, 0, False),
                    ("server_name", "nvarchar", 512, 0, False),
                ]
            if self.calls == 2:
                return [("PK_schema_migrations", "migration_id")]
            return [("UQ_schema_migrations_filename", "filename")]

    db_migrate.validate_ledger(FakeCursor())

    class IncompatibleCursor(FakeCursor):
        def fetchall(self):
            if self.calls == 1:
                return [
                    ("migration_id", "nvarchar", 200, 0, False),
                    ("filename", "nvarchar", 520, 0, False),
                    ("checksum_sha256", "char", 64, 0, False),
                    ("applied_at_utc", "datetime2", 8, 7, False),
                    ("applied_by", "nvarchar", 512, 0, False),
                    ("database_name", "nvarchar", 256, 0, False),
                    ("server_name", "nvarchar", 512, 0, False),
                ]
            return super().fetchall()

    with pytest.raises(db_migrate.MigrationError, match="incompatible definitions"):
        db_migrate.validate_ledger(IncompatibleCursor())


def test_validate_ledger_rejects_wrong_primary_key():
    class FakeCursor:
        def __init__(self):
            self.calls = 0

        def execute(self, _statement):
            self.calls += 1
            return self

        def fetchall(self):
            if self.calls == 1:
                return [
                    ("migration_id", "nvarchar", 400, 0, False),
                    ("filename", "nvarchar", 520, 0, False),
                    ("checksum_sha256", "char", 64, 0, False),
                    ("applied_at_utc", "datetime2", 8, 7, False),
                    ("applied_by", "nvarchar", 512, 0, False),
                    ("database_name", "nvarchar", 256, 0, False),
                    ("server_name", "nvarchar", 512, 0, False),
                ]
            if self.calls == 2:
                return [("PK_wrong", "filename")]
            return [("UQ_schema_migrations_filename", "filename")]

    with pytest.raises(db_migrate.MigrationError, match="primary key"):
        db_migrate.validate_ledger(FakeCursor())


def test_employee_task_migration_checks_datetime2_scale_and_storage_length():
    entry = db_migrate.get_entry("012_employee_tasks")
    sql, _checksum = db_migrate.read_migration(entry)

    assert "(N'due_at', N'datetime2', 7, 3, 1)" in sql
    assert "(N'created_at', N'datetime2', 7, 3, 0)" in sql
    assert "(N'updated_at', N'datetime2', 7, 3, 0)" in sql
    assert "(N'completed_at', N'datetime2', 7, 3, 1)" in sql
    assert "actual.scale <> expected.scale" in sql
    # Catalog-definition normalization removes parentheses; the expected
    # title expression must use the same normalized representation.
    assert "(N'CK_employee_tasks_title', N'lenltrimrtrimtitlebetween1and200')" in sql
    assert "N'len(ltrim(rtrim(title)))between1and200'" not in sql


def test_validate_ledger_rejects_wrong_datetime2_precision():
    class WrongPrecisionCursor:
        def __init__(self):
            self.calls = 0

        def execute(self, _statement):
            self.calls += 1
            return self

        def fetchall(self):
            if self.calls == 1:
                return [
                    ("migration_id", "nvarchar", 400, 0, False),
                    ("filename", "nvarchar", 520, 0, False),
                    ("checksum_sha256", "char", 64, 0, False),
                    ("applied_at_utc", "datetime2", 8, 3, False),
                    ("applied_by", "nvarchar", 512, 0, False),
                    ("database_name", "nvarchar", 256, 0, False),
                    ("server_name", "nvarchar", 512, 0, False),
                ]
            return []

    with pytest.raises(db_migrate.MigrationError, match="incompatible definitions"):
        db_migrate.validate_ledger(WrongPrecisionCursor())


def test_employee_task_migration_validates_existing_constraints_and_indexes():
    entry = db_migrate.get_entry("012_employee_tasks")
    sql, _checksum = db_migrate.read_migration(entry)

    required_catalog_checks = [
        "PK_employee_tasks",
        "sys.default_constraints",
        "DF_employee_tasks",
        "CK_employee_tasks_title",
        "CK_employee_tasks_status",
        "CK_employee_tasks_priority",
        "CK_employee_tasks_completed_at",
        "sys.foreign_key_columns",
        "FK_employee_tasks_organization",
        "FK_employee_tasks_assignee_membership",
        "IX_employee_tasks_assignee_due_at",
        "IX_employee_tasks_organization_created_at",
        "sys.index_columns",
        "is_not_trusted",
        "is_disabled",
    ]
    for marker in required_catalog_checks:
        assert marker in sql


def test_employee_task_migration_does_not_approve_or_apply_it():
    entry = db_migrate.get_entry("012_employee_tasks")

    assert entry["status"] == "pending_review"
    assert entry.get("approved_database") is None
    assert entry.get("approved_sha256") is None
