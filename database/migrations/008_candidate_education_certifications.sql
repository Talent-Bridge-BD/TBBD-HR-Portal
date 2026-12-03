/*
    Migration 008: Candidate education and certifications.
    Idempotent; preserves existing data.
    This file is not executed automatically.
*/

SET NOCOUNT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID('dbo.candidate_education', 'U') IS NULL
    BEGIN
        CREATE TABLE dbo.candidate_education
        (
            id uniqueidentifier NOT NULL
                CONSTRAINT PK_candidate_education
                PRIMARY KEY DEFAULT NEWID(),
            candidate_id uniqueidentifier NOT NULL,
            degree_qualification nvarchar(200) NULL,
            institution nvarchar(250) NULL,
            field_of_study nvarchar(200) NULL,
            passing_year int NULL,
            result_gpa nvarchar(100) NULL,
            created_at datetime2 NOT NULL
                CONSTRAINT DF_candidate_education_created_at
                DEFAULT SYSUTCDATETIME(),
            updated_at datetime2 NOT NULL
                CONSTRAINT DF_candidate_education_updated_at
                DEFAULT SYSUTCDATETIME(),
            CONSTRAINT FK_candidate_education_candidate
                FOREIGN KEY (candidate_id)
                REFERENCES dbo.candidates(id)
        );

        CREATE INDEX IX_candidate_education_candidate_id
            ON dbo.candidate_education(candidate_id);
    END;

    IF OBJECT_ID('dbo.candidate_certifications', 'U') IS NULL
    BEGIN
        CREATE TABLE dbo.candidate_certifications
        (
            id uniqueidentifier NOT NULL
                CONSTRAINT PK_candidate_certifications
                PRIMARY KEY DEFAULT NEWID(),
            candidate_id uniqueidentifier NOT NULL,
            certification_name nvarchar(250) NOT NULL,
            issuing_organization nvarchar(250) NULL,
            issue_date date NULL,
            expiry_date date NULL,
            certificate_number nvarchar(150) NULL,
            supporting_document_id uniqueidentifier NULL,
            created_at datetime2 NOT NULL
                CONSTRAINT DF_candidate_certifications_created_at
                DEFAULT SYSUTCDATETIME(),
            updated_at datetime2 NOT NULL
                CONSTRAINT DF_candidate_certifications_updated_at
                DEFAULT SYSUTCDATETIME(),
            CONSTRAINT FK_candidate_certifications_candidate
                FOREIGN KEY (candidate_id)
                REFERENCES dbo.candidates(id)
        );

        CREATE INDEX IX_candidate_certifications_candidate_id
            ON dbo.candidate_certifications(candidate_id);
    END;

    COMMIT TRANSACTION;
    PRINT 'Migration 008 completed successfully.';
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
