#!/usr/bin/env python3
"""Conservative, explicit Azure SQL migration runner."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATION_DIR = ROOT / "database" / "migrations"
MANIFEST_PATH = MIGRATION_DIR / "manifest.json"

LEDGER_TABLE = "dbo.schema_migrations"

ALLOWED_STATUSES = {
    "legacy_unreconciled",
    "pending_review",
    "approved",
}

EXPECTED_LEDGER_COLUMNS = {
    "migration_id",
    "filename",
    "checksum_sha256",
    "applied_at_utc",
    "applied_by",
    "database_name",
    "server_name",
}


class MigrationError(Exception):
    """Raised when a migration cannot safely proceed."""


def load_manifest(path: Path = MANIFEST_PATH) -> list[dict]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MigrationError(f"Cannot load migration manifest: {exc}") from exc

    if manifest.get("format_version") != 1:
        raise MigrationError("Unsupported migration manifest format.")

    entries = manifest.get("migrations")
    if not isinstance(entries, list):
        raise MigrationError("Manifest migrations must be a list.")

    ids = []
    filenames = []

    for entry in entries:
        migration_id = entry.get("id")
        filename = entry.get("file")
        status = entry.get("status")

        if not isinstance(migration_id, str) or not migration_id.strip():
            raise MigrationError("Invalid migration ID.")

        if not isinstance(filename, str) or Path(filename).name != filename:
            raise MigrationError(f"Unsafe migration filename: {filename!r}")

        if status not in ALLOWED_STATUSES:
            raise MigrationError(
                f"Invalid status for migration {migration_id}: {status}"
            )

        ids.append(migration_id)
        filenames.append(filename)

        migration_path = MIGRATION_DIR / filename
        if not migration_path.is_file():
            raise MigrationError(f"Migration file missing: {migration_path}")

    if len(ids) != len(set(ids)):
        raise MigrationError("Duplicate migration IDs in manifest.")

    if len(filenames) != len(set(filenames)):
        raise MigrationError("Duplicate migration filenames in manifest.")

    return entries


def get_entry(migration_id: str) -> dict:
    matches = [
        entry for entry in load_manifest()
        if entry["id"] == migration_id
    ]

    if len(matches) != 1:
        raise MigrationError(f"Migration not found: {migration_id}")

    return matches[0]


def migration_path(entry: dict) -> Path:
    return MIGRATION_DIR / entry["file"]


def read_migration(entry: dict) -> tuple[str, str]:
    path = migration_path(entry)

    try:
        sql = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise MigrationError(f"Cannot read {path}: {exc}") from exc

    if not sql.strip():
        raise MigrationError("Migration SQL is empty.")

    if re.search(r"(?im)^[ \t]*GO(?:[ \t]+[0-9]+)?[ \t]*$", sql):
        raise MigrationError(
            "GO batch separators are unsupported. "
            "Do not execute this migration with this runner."
        )

    begin_count = len(
        re.findall(r"(?i)\bBEGIN\s+TRANSACTION\b", sql)
    )
    commit_count = len(
        re.findall(r"(?i)\bCOMMIT\s+TRANSACTION\b", sql)
    )

    if begin_count != commit_count:
        raise MigrationError(
            "Unbalanced explicit BEGIN/COMMIT TRANSACTION statements. "
            "Review the SQL before execution."
        )

    checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
    return sql, checksum


def require_approved(
    entry: dict,
    checksum: str,
    target_database: str,
) -> None:
    if entry["status"] != "approved":
        raise MigrationError(
            f"{entry['id']} is {entry['status']}, not approved."
        )

    if entry.get("approved_database") != target_database:
        raise MigrationError(
            f"{entry['id']} is approved for database "
            f"{entry.get('approved_database')!r}, "
            f"not {target_database!r}."
        )

    expected = entry.get("approved_sha256")

    if not isinstance(expected, str) or not re.fullmatch(
        r"[0-9a-f]{64}", expected
    ):
        raise MigrationError(
            "Approved migration has no valid approved_sha256."
        )

    if expected != checksum:
        raise MigrationError(
            "Migration checksum differs from approved_sha256. "
            "Approval is invalidated."
        )



def connect_sql(server: str, database: str):
    """Connect using the existing Azure CLI / App Service identity pattern."""
    try:
        import pyodbc
        from azure.identity import AzureCliCredential, DefaultAzureCredential
    except ImportError as exc:
        raise MigrationError(
            "Install project requirements before using database commands."
        ) from exc

    if os.environ.get("WEBSITE_SITE_NAME"):
        credential = DefaultAzureCredential()
    else:
        credential = AzureCliCredential()

    token = credential.get_token(
        "https://database.windows.net/.default"
    ).token

    token_bytes = token.encode("utf-16-le")
    token_struct = struct.pack(
        f"<I{len(token_bytes)}s",
        len(token_bytes),
        token_bytes,
    )

    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={server},1433;"
        f"DATABASE={database};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )

    return pyodbc.connect(
        connection_string,
        attrs_before={1256: token_struct},
        autocommit=False,
    )


def require_confirmation(args) -> None:
    if not args.server or not args.database:
        raise MigrationError(
            "Specify both --server and --database."
        )

    if args.confirm_database != args.database:
        raise MigrationError(
            "Database confirmation mismatch. "
            "Pass --confirm-database with the exact --database value."
        )


def ledger_exists(cursor) -> bool:
    row = cursor.execute(
        "SELECT OBJECT_ID(N'dbo.schema_migrations', N'U')"
    ).fetchone()
    return row is not None and row[0] is not None


def validate_ledger(cursor) -> None:
    cursor.execute(
        """
        SELECT
            c.name,
            TYPE_NAME(c.user_type_id),
            c.max_length,
            c.scale,
            c.is_nullable
        FROM sys.columns AS c
        WHERE c.object_id = OBJECT_ID(N'dbo.schema_migrations')
        """
    )
    actual = {
        row[0]: (row[1], row[2], row[3], bool(row[4]))
        for row in cursor.fetchall()
    }
    expected = {
        "migration_id": ("nvarchar", 400, 0, False),
        "filename": ("nvarchar", 520, 0, False),
        "checksum_sha256": ("char", 64, 0, False),
        "applied_at_utc": ("datetime2", 8, 7, False),
        "applied_by": ("nvarchar", 512, 0, False),
        "database_name": ("nvarchar", 256, 0, False),
        "server_name": ("nvarchar", 512, 0, False),
    }
    missing = EXPECTED_LEDGER_COLUMNS - set(actual)
    mismatched = {
        name: (expected[name], actual.get(name))
        for name in EXPECTED_LEDGER_COLUMNS & set(actual)
        if actual[name] != expected[name]
    }

    if missing or mismatched:
        details = []
        if missing:
            details.append(f"missing columns: {', '.join(sorted(missing))}")
        if mismatched:
            details.append(f"incompatible definitions: {mismatched}")
        raise MigrationError(
            "Existing migration ledger has an unexpected schema; "
            + "; ".join(details)
        )

    cursor.execute(
        """
        SELECT kc.name, c.name
        FROM sys.key_constraints AS kc
        JOIN sys.index_columns AS ic
          ON ic.object_id = kc.parent_object_id
         AND ic.index_id = kc.unique_index_id
         AND ic.key_ordinal > 0
        JOIN sys.columns AS c
          ON c.object_id = ic.object_id
         AND c.column_id = ic.column_id
        WHERE kc.parent_object_id = OBJECT_ID(N'dbo.schema_migrations')
          AND kc.type = 'PK'
        """
    )
    primary_keys = [(row[0], row[1]) for row in cursor.fetchall()]
    if primary_keys != [("PK_schema_migrations", "migration_id")]:
        raise MigrationError(
            "Existing migration ledger must have the expected "
            "PK_schema_migrations primary key on migration_id."
        )

    cursor.execute(
        """
        SELECT i.name, c.name
        FROM sys.indexes AS i
        JOIN sys.index_columns AS ic
          ON ic.object_id = i.object_id
         AND ic.index_id = i.index_id
         AND ic.key_ordinal > 0
        JOIN sys.columns AS c
          ON c.object_id = ic.object_id
         AND c.column_id = ic.column_id
        WHERE i.object_id = OBJECT_ID(N'dbo.schema_migrations')
          AND i.is_unique = 1
          AND i.is_primary_key = 0
          AND i.name = N'UQ_schema_migrations_filename'
        """
    )
    unique_indexes = [(row[0], row[1]) for row in cursor.fetchall()]
    if unique_indexes != [("UQ_schema_migrations_filename", "filename")]:
        raise MigrationError(
            "Existing migration ledger must have the expected "
            "UQ_schema_migrations_filename unique key on filename."
        )


def command_list(_args) -> None:
    for entry in load_manifest():
        print(
            f"{entry['status']:22} "
            f"{entry['id']} ({entry['file']})"
        )


def command_dry_run(args) -> None:
    entry = get_entry(args.migration_id)
    sql, checksum = read_migration(entry)

    print(f"Migration: {entry['id']}")
    print(f"File:      {entry['file']}")
    print(f"Status:    {entry['status']}")
    print(f"SHA-256:   {checksum}")
    print(f"SQL bytes: {len(sql.encode('utf-8'))}")
    print()
    print("SQL preview:")
    print("-" * 60)
    print(sql)
    print("-" * 60)
    print("DRY RUN ONLY: no database connection or SQL execution.")


def command_status(args) -> None:
    require_confirmation(args)

    connection = connect_sql(args.server, args.database)

    try:
        cursor = connection.cursor()

        if not ledger_exists(cursor):
            print("Migration ledger does not exist.")
            print("No historical migrations have been inferred.")
            return

        validate_ledger(cursor)

        cursor.execute(
            """
            SELECT migration_id, filename, checksum_sha256,
                   applied_at_utc, applied_by, database_name
            FROM dbo.schema_migrations
            ORDER BY applied_at_utc, migration_id
            """
        )

        rows = cursor.fetchall()

        if not rows:
            print("Migration ledger exists but contains no entries.")
            return

        for row in rows:
            print(
                f"{row.migration_id} | {row.filename} | "
                f"{row.checksum_sha256} | {row.applied_at_utc} | "
                f"{row.applied_by} | {row.database_name}"
            )
    finally:
        connection.close()


def ensure_runner_transaction(cursor) -> None:
    """Verify pyodbc's implicit transaction is active and committable."""
    state = cursor.execute(
        "SELECT @@TRANCOUNT, XACT_STATE()"
    ).fetchone()

    if state is None:
        raise MigrationError(
            "Could not verify the runner's database transaction."
        )

    tran_count, xact_state = state

    if tran_count != 1 or xact_state != 1:
        raise MigrationError(
            "Expected one active, committable runner transaction; "
            f"received @@TRANCOUNT={tran_count}, "
            f"XACT_STATE()={xact_state}."
        )


def command_bootstrap(args) -> None:
    require_confirmation(args)

    connection = connect_sql(args.server, args.database)

    try:
        cursor = connection.cursor()
        ensure_runner_transaction(cursor)

        if not ledger_exists(cursor):
            cursor.execute(
                """
                CREATE TABLE dbo.schema_migrations (
                    migration_id NVARCHAR(200) NOT NULL,
                    filename NVARCHAR(260) NOT NULL,
                    checksum_sha256 CHAR(64) NOT NULL,
                    applied_at_utc DATETIME2(7) NOT NULL
                        CONSTRAINT DF_schema_migrations_applied_at
                        DEFAULT SYSUTCDATETIME(),
                    applied_by NVARCHAR(256) NOT NULL,
                    database_name SYSNAME NOT NULL,
                    server_name NVARCHAR(256) NOT NULL,
                    CONSTRAINT PK_schema_migrations
                        PRIMARY KEY (migration_id),
                    CONSTRAINT UQ_schema_migrations_filename
                        UNIQUE (filename)
                )
                """
            )

        validate_ledger(cursor)
        connection.commit()

        print(
            f"Migration ledger is ready in {args.database} "
            f"on {args.server}."
        )
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def command_apply(args) -> None:
    require_confirmation(args)

    entry = get_entry(args.migration_id)
    sql, checksum = read_migration(entry)
    require_approved(entry, checksum, args.database)

    connection = connect_sql(args.server, args.database)

    try:
        cursor = connection.cursor()

        # The outer transaction keeps migration DDL and its ledger
        # record together. Balanced inner BEGIN/COMMIT statements in
        # reviewed scripts leave this outer transaction open.
        ensure_runner_transaction(cursor)
        cursor.execute("SET XACT_ABORT ON")

        if not ledger_exists(cursor):
            raise MigrationError(
                "Migration ledger does not exist. "
                "Bootstrap it explicitly first."
            )

        validate_ledger(cursor)

        cursor.execute(
            """
            SELECT checksum_sha256, filename
            FROM dbo.schema_migrations
            WHERE migration_id = ?
            """,
            entry["id"],
        )
        existing = cursor.fetchone()

        if existing:
            if existing.checksum_sha256 != checksum:
                raise MigrationError(
                    "This migration ID was already applied with a "
                    "different checksum. Manual reconciliation required."
                )

            if existing.filename != entry["file"]:
                raise MigrationError(
                    "Migration ID is already associated with another file."
                )

            connection.rollback()
            print("Migration already applied with matching checksum.")
            return

        cursor.execute(
            """
            SELECT migration_id
            FROM dbo.schema_migrations
            WHERE filename = ?
            """,
            entry["file"],
        )
        if cursor.fetchone():
            raise MigrationError(
                "Migration filename is already recorded under another ID."
            )

        cursor.execute(sql)

        # Drain any result sets returned by the migration.
        while cursor.nextset():
            pass

        transaction_state = cursor.execute(
            "SELECT @@TRANCOUNT, XACT_STATE()"
        ).fetchone()

        if transaction_state is None:
            raise MigrationError("Could not verify transaction state.")

        tran_count, xact_state = transaction_state

        if tran_count != 1 or xact_state != 1:
            raise MigrationError(
                "Migration did not leave the runner's outer transaction "
                "active and committable. Ledger entry will not be written."
            )

        cursor.execute(
            """
            INSERT INTO dbo.schema_migrations (
                migration_id,
                filename,
                checksum_sha256,
                applied_by,
                database_name,
                server_name
            )
            VALUES (
                ?, ?, ?, SUSER_SNAME(), DB_NAME(), CONVERT(NVARCHAR(256), @@SERVERNAME)
            )
            """,
            entry["id"],
            entry["file"],
            checksum,
        )

        connection.commit()

        print(f"Applied and recorded: {entry['id']}")
        print(f"Checksum: {checksum}")
        print(f"Database: {args.database}")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def add_database_arguments(parser) -> None:
    parser.add_argument("--server")
    parser.add_argument("--database")
    parser.add_argument("--confirm-database")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Explicit, checksum-verified SQL migration runner."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    listing = subparsers.add_parser("list")
    listing.set_defaults(handler=command_list)

    dry_run = subparsers.add_parser("dry-run")
    dry_run.add_argument("migration_id")
    dry_run.set_defaults(handler=command_dry_run)

    status = subparsers.add_parser("status")
    add_database_arguments(status)
    status.set_defaults(handler=command_status)

    bootstrap = subparsers.add_parser("bootstrap-ledger")
    add_database_arguments(bootstrap)
    bootstrap.set_defaults(handler=command_bootstrap)

    apply = subparsers.add_parser("apply")
    apply.add_argument("migration_id")
    add_database_arguments(apply)
    apply.set_defaults(handler=command_apply)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        args.handler(args)
        return 0
    except MigrationError as exc:
        print(f"Migration safety check failed: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            f"Migration command failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
