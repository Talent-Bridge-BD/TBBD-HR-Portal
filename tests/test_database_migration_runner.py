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
    required_ids = {
        "002_user_profiles",
        "011_candidate_full_address",
        "20261210_183200_core_recruitment_schema",
        "20261210_183202_audit_logs",
        "20261210_183201_ticketing_schema",
        "20261210_121551_ticketing_idempotency",
    }
    assert required_ids.issubset(set(ids))


def test_legacy_migrations_are_not_approved():
    for entry in db_migrate.load_manifest():
        if entry["status"] == "legacy_unreconciled":
            # Check the manifest gate without parsing or executing
            # historical SQL. Some legacy files contain GO batches.
            with pytest.raises(db_migrate.MigrationError):
                db_migrate.require_approved(entry, "0" * 64, "tbbd-hr-db-integration")


def test_pending_migration_requires_explicit_approval():
    entry = db_migrate.get_entry("011_candidate_full_address")
    sql, checksum = db_migrate.read_migration(entry)

    assert entry["status"] == "pending_review"
    assert "approved_database" not in entry
    assert "approved_sha256" not in entry

    with pytest.raises(db_migrate.MigrationError, match="not approved"):
        db_migrate.require_approved(
            entry, checksum, "tbbd-hr-db-integration"
        )

    with pytest.raises(db_migrate.MigrationError, match="not approved"):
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
    assert "pending_review" in output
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
