/*
    TBBD HR Portal - Employee Task Management
    Migration: 012_employee_tasks
    Status: PENDING REVIEW - NOT APPROVED FOR EXECUTION

    Creates the organization-scoped employee task table used by:
      - repositories/tasks.py
      - api/tasks.py

    This migration is additive. It does not insert, update, or delete
    existing application data. It intentionally contains no GO batch
    separators so it can be reviewed by scripts/db_migrate.py.

    Do not execute against integration or production until the target
    database has been inspected and this migration is explicitly approved.
*/

SET XACT_ABORT ON;

BEGIN TRANSACTION;

IF OBJECT_ID(N'dbo.employee_tasks', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.employee_tasks
    (
        id UNIQUEIDENTIFIER NOT NULL
            CONSTRAINT PK_employee_tasks PRIMARY KEY
            DEFAULT NEWSEQUENTIALID(),

        organization_id UNIQUEIDENTIFIER NOT NULL,

        title NVARCHAR(200) NOT NULL,

        description NVARCHAR(MAX) NULL,

        assigned_to_user_id NVARCHAR(100) NOT NULL,

        assigned_by_user_id NVARCHAR(100) NOT NULL,

        status NVARCHAR(20) NOT NULL
            CONSTRAINT DF_employee_tasks_status DEFAULT N'pending',

        priority NVARCHAR(20) NOT NULL
            CONSTRAINT DF_employee_tasks_priority DEFAULT N'normal',

        due_at DATETIME2(3) NULL,

        created_at DATETIME2(3) NOT NULL
            CONSTRAINT DF_employee_tasks_created_at DEFAULT SYSUTCDATETIME(),

        updated_at DATETIME2(3) NOT NULL
            CONSTRAINT DF_employee_tasks_updated_at DEFAULT SYSUTCDATETIME(),

        completed_at DATETIME2(3) NULL,

        CONSTRAINT FK_employee_tasks_organization
            FOREIGN KEY (organization_id)
            REFERENCES dbo.organizations(id),

        CONSTRAINT FK_employee_tasks_assignee_membership
            FOREIGN KEY (organization_id, assigned_to_user_id)
            REFERENCES dbo.organization_memberships(organization_id, user_id),

        CONSTRAINT CK_employee_tasks_title
            CHECK (LEN(LTRIM(RTRIM(title))) BETWEEN 1 AND 200),

        CONSTRAINT CK_employee_tasks_status
            CHECK (status IN (N'pending', N'in_progress', N'completed', N'cancelled')),

        CONSTRAINT CK_employee_tasks_priority
            CHECK (priority IN (N'low', N'normal', N'high', N'urgent')),

        CONSTRAINT CK_employee_tasks_completed_at
            CHECK (
                (status = N'completed' AND completed_at IS NOT NULL)
                OR (status <> N'completed' AND completed_at IS NULL)
            )
    );
END
ELSE
BEGIN
    /*
       A manually-created table may already exist in an environment.
       Refuse to silently treat an unknown schema as this migration.
       The reviewer must reconcile it before approving this migration.
    */
    IF COL_LENGTH(N'dbo.employee_tasks', N'id') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'organization_id') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'title') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'description') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'assigned_to_user_id') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'assigned_by_user_id') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'status') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'priority') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'due_at') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'created_at') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'updated_at') IS NULL
       OR COL_LENGTH(N'dbo.employee_tasks', N'completed_at') IS NULL
    BEGIN
        THROW 51012, 'Existing dbo.employee_tasks table has an incompatible schema. Manual reconciliation is required.', 1;
    END;

    /*
       Column-name presence alone is not sufficient: reject a manually-created
       table whose types, lengths, or nullability differ from this migration.
    */
    IF EXISTS (
        SELECT 1
        FROM (VALUES
            (N'id', N'uniqueidentifier', 16, 0, 0),
            (N'organization_id', N'uniqueidentifier', 16, 0, 0),
            (N'title', N'nvarchar', 400, 0, 0),
            (N'description', N'nvarchar', -1, 0, 1),
            (N'assigned_to_user_id', N'nvarchar', 200, 0, 0),
            (N'assigned_by_user_id', N'nvarchar', 200, 0, 0),
            (N'status', N'nvarchar', 40, 0, 0),
            (N'priority', N'nvarchar', 40, 0, 0),
            (N'due_at', N'datetime2', 7, 3, 1),
            (N'created_at', N'datetime2', 7, 3, 0),
            (N'updated_at', N'datetime2', 7, 3, 0),
            (N'completed_at', N'datetime2', 7, 3, 1)
        ) AS expected(name, type_name, max_length, scale, is_nullable)
        LEFT JOIN sys.columns AS actual
          ON actual.object_id = OBJECT_ID(N'dbo.employee_tasks')
         AND actual.name = expected.name
        LEFT JOIN sys.types AS actual_type
          ON actual_type.user_type_id = actual.user_type_id
        WHERE actual.column_id IS NULL
           OR actual_type.name <> expected.type_name
           OR actual.max_length <> expected.max_length
           OR actual.scale <> expected.scale
           OR actual.is_nullable <> expected.is_nullable
    )
    BEGIN
        THROW 51013, 'Existing dbo.employee_tasks column definitions are incompatible. Manual reconciliation is required.', 1;
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'CK_employee_tasks_title'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT CK_employee_tasks_title
            CHECK (LEN(LTRIM(RTRIM(title))) BETWEEN 1 AND 200);
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'CK_employee_tasks_status'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT CK_employee_tasks_status
            CHECK (status IN (N'pending', N'in_progress', N'completed', N'cancelled'));
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'CK_employee_tasks_priority'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT CK_employee_tasks_priority
            CHECK (priority IN (N'low', N'normal', N'high', N'urgent'));
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.check_constraints
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'CK_employee_tasks_completed_at'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT CK_employee_tasks_completed_at
            CHECK (
                (status = N'completed' AND completed_at IS NOT NULL)
                OR (status <> N'completed' AND completed_at IS NULL)
            );
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.foreign_keys
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'FK_employee_tasks_organization'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT FK_employee_tasks_organization
            FOREIGN KEY (organization_id)
            REFERENCES dbo.organizations(id);
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.foreign_keys
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'FK_employee_tasks_assignee_membership'
    )
    BEGIN
        ALTER TABLE dbo.employee_tasks
            ADD CONSTRAINT FK_employee_tasks_assignee_membership
            FOREIGN KEY (organization_id, assigned_to_user_id)
            REFERENCES dbo.organization_memberships(organization_id, user_id);
    END;
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dbo.employee_tasks')
      AND name = N'IX_employee_tasks_assignee_due_at'
)
BEGIN
    CREATE INDEX IX_employee_tasks_assignee_due_at
        ON dbo.employee_tasks(assigned_to_user_id, due_at, created_at DESC)
        INCLUDE (organization_id, status, priority, title);
END;

IF NOT EXISTS (
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'dbo.employee_tasks')
      AND name = N'IX_employee_tasks_organization_created_at'
)
BEGIN
    CREATE INDEX IX_employee_tasks_organization_created_at
        ON dbo.employee_tasks(organization_id, created_at DESC)
        INCLUDE (assigned_to_user_id, status, priority, due_at, title);
END;

COMMIT TRANSACTION;
