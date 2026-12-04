# Database migrations

## Safety policy

Migrations are forward-only and require explicit review and approval.
The migration runner does not automatically apply migrations.

The manifest is the authoritative record of migration status. Entries
marked `legacy_unreconciled` are inventory records only and are not
approved for execution.

The runner rejects SQL files containing `GO` batch separators. Such
migrations require separate review and an appropriate execution strategy.
Do not modify SQL merely to bypass this safeguard.

## Migration 011: candidate full address

`011_candidate_full_address.sql` adds the nullable
`dbo.candidates.full_address` column. Its approval is restricted to:

- Server: `tbbd-sql-sea.database.windows.net`
- Database: `tbbd-hr-db-integration`
- SHA-256: `77a333c8d6295797acb2d7898e507284117bc94859d167afb2d6cd7d75063cc0`

This approval does not authorize execution against production,
production-derived databases, or any other database.

The migration requires `dbo.candidates` to exist. It does not create a
candidate baseline schema. If that table is absent, the migration stops.

## Runner commands

- `list` displays manifest entries.
- `dry-run` displays a migration and checksum without connecting to SQL.
- `status` performs a read-only database status check.
- `bootstrap-ledger` creates the migration ledger and changes the database.
- `apply` executes an approved migration and records its checksum.

Database-changing commands require explicit target confirmation. The
ledger must be bootstrapped separately before applying migrations.

## Current execution status

This integration adds migration tooling, tests, inventory metadata,
and documentation. It does not execute SQL or establish a database
connection. No migration execution is implied by inclusion in the repository.
