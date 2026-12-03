SET XACT_ABORT ON;
BEGIN TRANSACTION;

IF COL_LENGTH('dbo.candidates', 'date_of_birth') IS NULL
    ALTER TABLE dbo.candidates ADD date_of_birth DATE NULL;

IF COL_LENGTH('dbo.candidates', 'gender') IS NULL
    ALTER TABLE dbo.candidates ADD gender NVARCHAR(30) NULL;

IF COL_LENGTH('dbo.candidates', 'nationality') IS NULL
    ALTER TABLE dbo.candidates ADD nationality NVARCHAR(100) NULL;

IF COL_LENGTH('dbo.candidates', 'nid_number') IS NULL
    ALTER TABLE dbo.candidates ADD nid_number NVARCHAR(50) NULL;

IF COL_LENGTH('dbo.candidates', 'full_address') IS NULL
    ALTER TABLE dbo.candidates ADD full_address NVARCHAR(1000) NULL;

COMMIT TRANSACTION;
