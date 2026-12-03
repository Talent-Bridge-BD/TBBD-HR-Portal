/*
    Migration 009: Support optional candidate Education fields.

    Adapts the existing dbo.candidate_education table.
    Preserves existing rows and does not execute automatically.
    Review the live schema before applying.
*/

SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID('dbo.candidate_education', 'U') IS NULL
    BEGIN
        THROW 51009,
            'dbo.candidate_education does not exist. Review the schema before applying migration 009.',
            1;
    END;

    IF COL_LENGTH('dbo.candidate_education', 'degree_qualification') IS NULL
       OR COL_LENGTH('dbo.candidate_education', 'institution') IS NULL
    BEGIN
        THROW 51010,
            'Expected existing Education columns were not found. Migration 009 was not applied.',
            1;
    END;

    IF EXISTS (
        SELECT 1
        FROM sys.columns
        WHERE object_id = OBJECT_ID('dbo.candidate_education')
          AND name = 'degree_qualification'
          AND is_nullable = 0
    )
    BEGIN
        ALTER TABLE dbo.candidate_education
            ALTER COLUMN degree_qualification nvarchar(200) NULL;
    END;

    IF EXISTS (
        SELECT 1
        FROM sys.columns
        WHERE object_id = OBJECT_ID('dbo.candidate_education')
          AND name = 'institution'
          AND is_nullable = 0
    )
    BEGIN
        ALTER TABLE dbo.candidate_education
            ALTER COLUMN institution nvarchar(250) NULL;
    END;

    IF COL_LENGTH('dbo.candidate_education', 'passing_year') IS NULL
    BEGIN
        ALTER TABLE dbo.candidate_education
            ADD passing_year int NULL;
    END;

    IF COL_LENGTH('dbo.candidate_education', 'result_gpa') IS NULL
    BEGIN
        ALTER TABLE dbo.candidate_education
            ADD result_gpa nvarchar(100) NULL;
    END;

    COMMIT TRANSACTION;
    PRINT 'Migration 009 prepared successfully.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
