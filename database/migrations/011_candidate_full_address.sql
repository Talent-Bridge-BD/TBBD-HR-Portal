/*
    Migration 011: Add candidate full address.

    Adds the optional full_address column required by the
    candidate profile repository.

    Preserves existing address, city, and country columns.
    Does not overwrite or migrate existing candidate data.

    Review the live database before execution.
*/

SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.candidates', N'U') IS NULL
    BEGIN
        THROW 51011,
            'dbo.candidates does not exist. Migration 011 was not applied.',
            1;
    END;

    IF COL_LENGTH(N'dbo.candidates', N'full_address') IS NULL
    BEGIN
        ALTER TABLE dbo.candidates
            ADD full_address NVARCHAR(1000) NULL;
    END;

    COMMIT TRANSACTION;

    PRINT 'Migration 011 prepared successfully.';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;

    THROW;
END CATCH;
