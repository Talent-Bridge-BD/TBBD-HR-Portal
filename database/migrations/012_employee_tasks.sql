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

    /*
       Existing-table constraints must match the intended definitions.
       Missing PK/defaults are not synthesized: manual reconciliation is
       required because changing these can affect existing data and callers.
    */
    IF NOT EXISTS (
        SELECT 1
        FROM sys.key_constraints AS kc
        JOIN sys.index_columns AS ic
          ON ic.object_id = kc.parent_object_id
         AND ic.index_id = kc.unique_index_id
         AND ic.key_ordinal = 1
        JOIN sys.columns AS c
          ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE kc.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND kc.type = 'PK'
          AND kc.name = N'PK_employee_tasks'
          AND c.name = N'id'
          AND ic.key_ordinal = 1
          AND NOT EXISTS (
              SELECT 1
              FROM sys.index_columns AS extra
              WHERE extra.object_id = ic.object_id
                AND extra.index_id = ic.index_id
                AND extra.key_ordinal > 1
          )
    )
    BEGIN
        THROW 51014, 'Existing dbo.employee_tasks primary key is missing or incompatible.', 1;
    END;

    IF EXISTS (
        SELECT expected.column_name, expected.definition
        FROM (VALUES
            (N'status', N'(n''pending'')'),
            (N'priority', N'(n''normal'')'),
            (N'created_at', N'(sysutcdatetime())'),
            (N'updated_at', N'(sysutcdatetime())')
        ) AS expected(column_name, definition)
        EXCEPT
        SELECT c.name, LOWER(REPLACE(REPLACE(REPLACE(REPLACE(dc.definition, N' ', N''), N'[', N''), N']', N''), NCHAR(13), N''))
        FROM sys.default_constraints AS dc
        JOIN sys.columns AS c
          ON c.object_id = dc.parent_object_id AND c.column_id = dc.parent_column_id
        WHERE dc.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
    )
    OR EXISTS (
        SELECT c.name, LOWER(REPLACE(REPLACE(REPLACE(REPLACE(dc.definition, N' ', N''), N'[', N''), N']', N''), NCHAR(13), N''))
        FROM sys.default_constraints AS dc
        JOIN sys.columns AS c
          ON c.object_id = dc.parent_object_id AND c.column_id = dc.parent_column_id
        WHERE dc.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND c.name IN (N'status', N'priority', N'created_at', N'updated_at')
        EXCEPT
        SELECT expected.column_name, expected.definition
        FROM (VALUES
            (N'status', N'(n''pending'')'),
            (N'priority', N'(n''normal'')'),
            (N'created_at', N'(sysutcdatetime())'),
            (N'updated_at', N'(sysutcdatetime())')
        ) AS expected(column_name, definition)
    )
    BEGIN
        THROW 51015, 'Existing dbo.employee_tasks default constraints are missing or incompatible.', 1;
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM sys.default_constraints AS dc
        JOIN sys.columns AS c
          ON c.object_id = dc.parent_object_id AND c.column_id = dc.parent_column_id
        WHERE dc.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND c.name = N'id'
          AND LOWER(REPLACE(REPLACE(REPLACE(dc.definition, N' ', N''), N'[', N''), N']', N'')) LIKE N'%newsequentialid%'
    )
    BEGIN
        THROW 51016, 'Existing dbo.employee_tasks id default is missing or incompatible.', 1;
    END;

    /* Validate check definitions and ensure every check is enabled/trusted. */
    IF EXISTS (
        SELECT 1
        FROM (VALUES
            (N'CK_employee_tasks_title', N'len(ltrim(rtrim(title)))between1and200'),
            (N'CK_employee_tasks_status', N'statusinn''pending'',n''in_progress'',n''completed'',n''cancelled'''),
            (N'CK_employee_tasks_priority', N'priorityinn''low'',n''normal'',n''high'',n''urgent'''),
            (N'CK_employee_tasks_completed_at', N'status=n''completed''andcompleted_atisnotnullorstatus<>n''completed''andcompleted_atisnull')
        ) AS expected(name, normalized_definition)
        LEFT JOIN sys.check_constraints AS cc
          ON cc.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
         AND cc.name = expected.name
        WHERE cc.object_id IS NULL
           OR cc.is_disabled = 1
           OR cc.is_not_trusted = 1
           OR LOWER(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(cc.definition, N' ', N''), NCHAR(10), N''), NCHAR(13), N''), N'[', N''), N']', N''), N'(', N''), N')', N'')) 
                NOT LIKE N'%' + expected.normalized_definition + N'%'
    )
    BEGIN
        THROW 51017, 'Existing dbo.employee_tasks check constraints are missing, untrusted, disabled, or incompatible.', 1;
    END;

    /* Validate exact FK column order and referenced key mappings. */
    IF EXISTS (
        SELECT 1
        FROM sys.foreign_keys AS fk
        WHERE fk.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND fk.name = N'FK_employee_tasks_organization'
          AND (
              fk.referenced_object_id <> OBJECT_ID(N'dbo.organizations')
              OR fk.is_disabled = 1 OR fk.is_not_trusted = 1
              OR (SELECT COUNT(*) FROM sys.foreign_key_columns AS fkc WHERE fkc.constraint_object_id = fk.object_id) <> 1
              OR NOT EXISTS (
                  SELECT 1
                  FROM sys.foreign_key_columns AS fkc
                  JOIN sys.columns AS pc ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
                  JOIN sys.columns AS rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
                  WHERE fkc.constraint_object_id = fk.object_id
                    AND pc.name = N'organization_id' AND rc.name = N'id'
                    AND fkc.constraint_column_id = 1
              )
          )
    )
    OR NOT EXISTS (
        SELECT 1 FROM sys.foreign_keys
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'FK_employee_tasks_organization'
    )
    OR EXISTS (
        SELECT 1
        FROM sys.foreign_keys AS fk
        WHERE fk.parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND fk.name = N'FK_employee_tasks_assignee_membership'
          AND (
              fk.referenced_object_id <> OBJECT_ID(N'dbo.organization_memberships')
              OR fk.is_disabled = 1 OR fk.is_not_trusted = 1
              OR (SELECT COUNT(*) FROM sys.foreign_key_columns AS fkc WHERE fkc.constraint_object_id = fk.object_id) <> 2
              OR EXISTS (
                  SELECT expected.parent_column, expected.referenced_column, expected.ordinal
                  FROM (VALUES
                      (N'organization_id', N'organization_id', 1),
                      (N'assigned_to_user_id', N'user_id', 2)
                  ) AS expected(parent_column, referenced_column, ordinal)
                  EXCEPT
                  SELECT pc.name, rc.name, fkc.constraint_column_id
                  FROM sys.foreign_key_columns AS fkc
                  JOIN sys.columns AS pc ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
                  JOIN sys.columns AS rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
                  WHERE fkc.constraint_object_id = fk.object_id
              )
          )
    )
    OR NOT EXISTS (
        SELECT 1 FROM sys.foreign_keys
        WHERE parent_object_id = OBJECT_ID(N'dbo.employee_tasks')
          AND name = N'FK_employee_tasks_assignee_membership'
    )
    BEGIN
        THROW 51018, 'Existing dbo.employee_tasks foreign-key definitions are missing or incompatible.', 1;
    END;
END;

IF NOT EXISTS (
IF EXISTS (
    SELECT 1
    FROM sys.indexes AS i
    WHERE i.object_id = OBJECT_ID(N'dbo.employee_tasks')
      AND i.name = N'IX_employee_tasks_assignee_due_at'
      AND (
          i.is_unique <> 0 OR i.has_filter <> 0 OR i.is_disabled <> 0
          OR i.is_hypothetical <> 0 OR i.type <> 2
          OR EXISTS (
              SELECT expected.column_name, expected.key_ordinal, expected.is_included, expected.is_descending
              FROM (VALUES
                  (N'assigned_to_user_id', 1, 0, 0),
                  (N'due_at', 2, 0, 0),
                  (N'created_at', 3, 0, 1),
                  (N'organization_id', 0, 1, 0),
                  (N'status', 0, 1, 0),
                  (N'priority', 0, 1, 0),
                  (N'title', 0, 1, 0)
              ) AS expected(column_name, key_ordinal, is_included, is_descending)
              EXCEPT
              SELECT c.name, ic.key_ordinal, CONVERT(int, ic.is_included_column), CONVERT(int, ic.is_descending_key)
              FROM sys.index_columns AS ic
              JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
              WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id
          )
          OR EXISTS (
              SELECT c.name, ic.key_ordinal, CONVERT(int, ic.is_included_column), CONVERT(int, ic.is_descending_key)
              FROM sys.index_columns AS ic
              JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
              WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id
              EXCEPT
              SELECT expected.column_name, expected.key_ordinal, expected.is_included, expected.is_descending
              FROM (VALUES
                  (N'assigned_to_user_id', 1, 0, 0),
                  (N'due_at', 2, 0, 0),
                  (N'created_at', 3, 0, 1),
                  (N'organization_id', 0, 1, 0),
                  (N'status', 0, 1, 0),
                  (N'priority', 0, 1, 0),
                  (N'title', 0, 1, 0)
              ) AS expected(column_name, key_ordinal, is_included, is_descending)
          )
      )
)
BEGIN
    THROW 51019, 'Existing IX_employee_tasks_assignee_due_at index has an incompatible definition.', 1;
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

IF EXISTS (
    SELECT 1
    FROM sys.indexes AS i
    WHERE i.object_id = OBJECT_ID(N'dbo.employee_tasks')
      AND i.name = N'IX_employee_tasks_organization_created_at'
      AND (
          i.is_unique <> 0 OR i.has_filter <> 0 OR i.is_disabled <> 0
          OR i.is_hypothetical <> 0 OR i.type <> 2
          OR EXISTS (
              SELECT expected.column_name, expected.key_ordinal, expected.is_included, expected.is_descending
              FROM (VALUES
                  (N'organization_id', 1, 0, 0),
                  (N'created_at', 2, 0, 1),
                  (N'assigned_to_user_id', 0, 1, 0),
                  (N'status', 0, 1, 0),
                  (N'priority', 0, 1, 0),
                  (N'due_at', 0, 1, 0),
                  (N'title', 0, 1, 0)
              ) AS expected(column_name, key_ordinal, is_included, is_descending)
              EXCEPT
              SELECT c.name, ic.key_ordinal, CONVERT(int, ic.is_included_column), CONVERT(int, ic.is_descending_key)
              FROM sys.index_columns AS ic
              JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
              WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id
          )
          OR EXISTS (
              SELECT c.name, ic.key_ordinal, CONVERT(int, ic.is_included_column), CONVERT(int, ic.is_descending_key)
              FROM sys.index_columns AS ic
              JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
              WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id
              EXCEPT
              SELECT expected.column_name, expected.key_ordinal, expected.is_included, expected.is_descending
              FROM (VALUES
                  (N'organization_id', 1, 0, 0),
                  (N'created_at', 2, 0, 1),
                  (N'assigned_to_user_id', 0, 1, 0),
                  (N'status', 0, 1, 0),
                  (N'priority', 0, 1, 0),
                  (N'due_at', 0, 1, 0),
                  (N'title', 0, 1, 0)
              ) AS expected(column_name, key_ordinal, is_included, is_descending)
          )
      )
)
BEGIN
    THROW 51020, 'Existing IX_employee_tasks_organization_created_at index has an incompatible definition.', 1;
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
