-- Migration 024: Ticketing idempotency
--
-- Prevents retries of the same logical ticket creation from
-- creating additional ticketing records.
--
-- One application may still have multiple legitimate tickets.
-- Do not execute against production without separate approval.

SET XACT_ABORT ON;

BEGIN TRANSACTION;

IF OBJECT_ID('dbo.ticketing_idempotency', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.ticketing_idempotency
    (
        user_id NVARCHAR(100) NOT NULL,
        idempotency_key NVARCHAR(128) NOT NULL,
        request_hash CHAR(64) NOT NULL,
        ticketing_id UNIQUEIDENTIFIER NOT NULL,
        created_at DATETIME2(3) NOT NULL
            CONSTRAINT DF_ticketing_idempotency_created_at
            DEFAULT SYSUTCDATETIME(),

        CONSTRAINT PK_ticketing_idempotency
            PRIMARY KEY (user_id, idempotency_key),

        CONSTRAINT UQ_ticketing_idempotency_ticketing_id
            UNIQUE (ticketing_id),

        CONSTRAINT FK_ticketing_idempotency_ticketing
            FOREIGN KEY (ticketing_id)
            REFERENCES dbo.ticketing(id)
    );
END;

COMMIT TRANSACTION;
GO
