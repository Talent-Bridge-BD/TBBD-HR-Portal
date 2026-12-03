# TBBD-HR-Portal Database Migration Policy

## Principles

- Migrations are forward-only.
- Never rewrite an applied historical migration.
- Never automatically execute every SQL file in this directory.
- Every migration must have an explicit, unique migration ID.
- Every applied migration must have a SHA-256 checksum recorded in
  the database migration ledger.
- A checksum mismatch on an applied migration is a hard failure.
- A migration must be reviewed and explicitly approved before execution.
- Preserve existing database records and schema unless an approved
  migration explicitly requires an additive change.
- Production database changes require explicit authorization.

## Existing migration reconciliation

The existing numbered migration files have uncertain execution history.
There are duplicate 007 and 008 prefixes.

Their presence in this repository does not prove that they were applied.
They are marked `legacy_unreconciled` in `manifest.json`.

Do not automatically replay or mark these migrations as applied.

Migration 010 already defines `dbo.candidates.full_address`.
The live database was inspected and does not contain that column.

Migration 011 is a proposed corrective migration that adds only
`full_address NVARCHAR(1000) NULL`. It remains `pending_review`.

Do not execute migration 010 or 011 until the live schema and migration
history have been reconciled and the selected corrective migration
has received explicit approval.

## New migration naming

New migrations should use unique timestamp-based identifiers:

`YYYYMMDD_HHMMSS_short_description.sql`

Do not reuse numeric prefixes.

## Required review

Before approving a migration:

1. Inspect the complete SQL.
2. Verify the target database and schema.
3. Check existing columns, indexes, constraints and data.
4. Confirm the migration preserves existing data.
5. Add automated tests where applicable.
6. Verify transaction and rollback behavior.
7. Record the reviewed SHA-256 checksum.

## Execution policy

The future migration runner must:

- Default to read-only dry-run.
- Require an explicitly selected migration.
- Reject `legacy_unreconciled` and `pending_review` migrations.
- Use Microsoft Entra authentication.
- Record the filename, migration ID, checksum, UTC application time
  and executing identity.
- Apply the migration and ledger record atomically where supported.
- Refuse changed checksums for previously applied migrations.
- Never automatically mark unknown historical migrations as applied.

## Production protection

No migration is authorized for production merely because it exists
in this directory or appears in the manifest.

Production execution requires separate explicit approval.
