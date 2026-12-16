from __future__ import annotations

import os
import struct
from datetime import datetime, timezone
from abc import ABC, abstractmethod

import pyodbc
from azure.identity import AzureCliCredential, DefaultAzureCredential

from models.employer_dashboard import (
    EmployerDashboard,
    EmployerDashboardStats,
    EmployerPipeline,
)
from services.authorization import AuthorizationContext


class EmployerDashboardRepository(ABC):
    @abstractmethod
    def get_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        raise NotImplementedError

    @abstractmethod
    def get_restricted_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        raise NotImplementedError

    def get_global_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
    ) -> EmployerDashboard:
        raise NotImplementedError(
            "Global dashboard is not implemented by this repository"
        )


class InMemoryEmployerDashboardRepository(EmployerDashboardRepository):
    def __init__(self, dashboard: EmployerDashboard | None = None):
        self.dashboard = dashboard

    def get_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        if self.dashboard is None:
            raise RuntimeError("Employer dashboard test data has not been configured")

        return EmployerDashboard(
            employer_name=employer_name,
            organization_name=self.dashboard.organization_name,
            stats=self.dashboard.stats,
            pipeline=self.dashboard.pipeline,
        )

    def get_restricted_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        if self.dashboard is None:
            raise RuntimeError("Employer dashboard test data has not been configured")
        return EmployerDashboard(
            employer_name=employer_name,
            organization_name=self.dashboard.organization_name,
            stats=EmployerDashboardStats(
                active_jobs=self.dashboard.stats.active_jobs,
                new_applications=0,
                candidates_pipeline=0,
                interviews_upcoming=0,
            ),
            pipeline=EmployerPipeline(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        )

    def get_global_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
    ) -> EmployerDashboard:
        if not context.is_global_administrator:
            raise PermissionError("Global Administrator access is required")

        if self.dashboard is None:
            raise RuntimeError("Employer dashboard test data has not been configured")

        return EmployerDashboard(
            employer_name=employer_name,
            organization_name=None,
            stats=self.dashboard.stats,
            pipeline=self.dashboard.pipeline,
        )


class SqlEmployerDashboardRepository(EmployerDashboardRepository):
    """
    Azure SQL implementation for the Employer Dashboard.

    All recruitment queries are restricted to the explicitly selected
    organization. EmployerDashboardService enforces organization access.
    """

    SQL_ACCESS_TOKEN_ATTRIBUTE = 1256
    SQL_SCOPE = "https://database.windows.net/.default"

    def __init__(
        self,
        server: str | None = None,
        database: str | None = None,
    ):
        self.server = server or os.environ.get(
            "SQL_SERVER",
            "tbbd-sql-sea.database.windows.net",
        )
        self.database = database or os.environ.get(
            "SQL_DATABASE",
            "tbbd-hr-db",
        )
        if os.environ.get("WEBSITE_SITE_NAME"):
            self.credential = DefaultAzureCredential()
        else:
            self.credential = AzureCliCredential()

    def _connection(self) -> pyodbc.Connection:
        token = self.credential.get_token(self.SQL_SCOPE).token
        token_bytes = token.encode("utf-16-le")
        token_struct = struct.pack(
            f"<I{len(token_bytes)}s",
            len(token_bytes),
            token_bytes,
        )

        connection_string = (
            "DRIVER={ODBC Driver 18 for SQL Server};"
            f"SERVER={self.server},1433;"
            f"DATABASE={self.database};"
            "Encrypt=yes;"
            "TrustServerCertificate=no;"
            "Connection Timeout=30;"
        )

        return pyodbc.connect(
            connection_string,
            attrs_before={
                self.SQL_ACCESS_TOKEN_ATTRIBUTE: token_struct,
            },
        )


    def get_global_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
    ) -> EmployerDashboard:
        if not context.is_global_administrator:
            raise PermissionError("Global Administrator access is required")

        with self._connection() as connection:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.jobs
                WHERE status = N'open'
                """
            )
            active_jobs = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.applications AS a
                INNER JOIN dbo.jobs AS j
                    ON j.id = a.job_id
                WHERE a.status = N'submitted'
                """
            )
            new_applications = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.candidates AS c
                WHERE c.workflow_status NOT IN (N'Completed')
                  AND EXISTS (
                    SELECT 1
                    FROM dbo.applications AS a
                    INNER JOIN dbo.jobs AS j
                        ON j.id = a.job_id
                    WHERE a.candidate_id = c.id
                      AND a.status NOT IN (N'rejected', N'withdrawn')
                  )
                """
            )
            candidates_pipeline = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.interviews AS i
                INNER JOIN dbo.applications AS a
                    ON a.id = i.application_id
                INNER JOIN dbo.jobs AS j
                    ON j.id = a.job_id
                WHERE i.status IN (N'scheduled', N'rescheduled')
                  AND i.scheduled_start >= SYSUTCDATETIME()
                """
            )
            interviews_upcoming = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT
                    c.workflow_status AS status,
                    COUNT(*) AS status_count
                FROM dbo.candidates AS c
                WHERE EXISTS (
                    SELECT 1
                    FROM dbo.applications AS a
                    INNER JOIN dbo.jobs AS j
                        ON j.id = a.job_id
                    WHERE a.candidate_id = c.id
                      AND a.status NOT IN (N'rejected', N'withdrawn')
                )
                GROUP BY c.workflow_status
                """
            )

            pipeline_counts = {
                "Applied": 0,
                "Screening": 0,
                "Interview": 0,
                "Trade Test": 0,
                "Medical": 0,
                "Visa Processing": 0,
                "Ticketing": 0,
                "Onboarding": 0,
                "Deployment": 0,
                "Completed": 0,
            }

            for row in cursor.fetchall():
                if row.status in pipeline_counts:
                    pipeline_counts[row.status] = int(row.status_count)

            return EmployerDashboard(
                employer_name=employer_name,
                organization_name=None,
                stats=EmployerDashboardStats(
                    active_jobs=active_jobs,
                    new_applications=new_applications,
                    candidates_pipeline=candidates_pipeline,
                    interviews_upcoming=interviews_upcoming,
                ),
                pipeline=EmployerPipeline(
                    applied=pipeline_counts["Applied"],
                    screening=pipeline_counts["Screening"],
                    interview=pipeline_counts["Interview"],
                    trade_test=pipeline_counts["Trade Test"],
                    medical=pipeline_counts["Medical"],
                    visa_processing=pipeline_counts["Visa Processing"],
                    ticketing=pipeline_counts["Ticketing"],
                    onboarding=pipeline_counts["Onboarding"],
                    deployment=pipeline_counts["Deployment"],
                    completed=pipeline_counts["Completed"],
                ),
            )

    def get_restricted_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        organization_id = str(organization_id or "").strip()
        if not organization_id:
            raise ValueError("A selected organization is required")

        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.jobs
                WHERE organization_id = CONVERT(uniqueidentifier, ?)
                  AND status = N'open'
                """,
                organization_id,
            )
            active_jobs = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT TOP (1) o.name
                FROM dbo.organizations AS o
                WHERE o.id = CONVERT(uniqueidentifier, ?)
                  AND o.status = N'active'
                ORDER BY o.name
                """,
                organization_id,
            )
            organization_row = cursor.fetchone()
            organization_name = (
                str(organization_row.name)
                if organization_row is not None
                else None
            )

        return EmployerDashboard(
            employer_name=employer_name,
            organization_name=organization_name,
            stats=EmployerDashboardStats(
                active_jobs=active_jobs,
                new_applications=0,
                candidates_pipeline=0,
                interviews_upcoming=0,
            ),
            pipeline=EmployerPipeline(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        )

    def get_dashboard(
        self,
        context: AuthorizationContext,
        employer_name: str,
        organization_id: str,
    ) -> EmployerDashboard:
        organization_id = str(organization_id or "").strip()
        if not organization_id:
            raise ValueError("A selected organization is required")

        with self._connection() as connection:
            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.jobs
                WHERE organization_id = CONVERT(uniqueidentifier, ?)
                  AND status = N'open'
                """,
                organization_id,
            )
            active_jobs = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.applications AS a
                INNER JOIN dbo.jobs AS j
                    ON j.id = a.job_id
                WHERE j.organization_id = CONVERT(uniqueidentifier, ?)
                  AND a.status = N'submitted'
                """,
                organization_id,
            )
            new_applications = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.candidates AS c
                WHERE c.workflow_status NOT IN (N'Completed')
                  AND EXISTS (
                    SELECT 1
                    FROM dbo.applications AS a
                    INNER JOIN dbo.jobs AS j
                        ON j.id = a.job_id
                    WHERE a.candidate_id = c.id
                      AND j.organization_id = CONVERT(uniqueidentifier, ?)
                      AND a.status NOT IN (N'rejected', N'withdrawn')
                  )
                """,
                organization_id,
            )
            candidates_pipeline = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.interviews AS i
                INNER JOIN dbo.applications AS a
                    ON a.id = i.application_id
                INNER JOIN dbo.jobs AS j
                    ON j.id = a.job_id
                WHERE j.organization_id = CONVERT(uniqueidentifier, ?)
                  AND i.status IN (N'scheduled', N'rescheduled')
                  AND i.scheduled_start >= SYSUTCDATETIME()
                """,
                organization_id,
            )
            interviews_upcoming = int(cursor.fetchone()[0])

            cursor.execute(
                """
                SELECT
                    c.workflow_status AS status,
                    COUNT(*) AS status_count
                FROM dbo.candidates AS c
                WHERE EXISTS (
                    SELECT 1
                    FROM dbo.applications AS a
                    INNER JOIN dbo.jobs AS j
                        ON j.id = a.job_id
                    WHERE a.candidate_id = c.id
                      AND j.organization_id = CONVERT(uniqueidentifier, ?)
                      AND a.status NOT IN (N'rejected', N'withdrawn')
                )
                GROUP BY c.workflow_status
                """,
                organization_id,
            )

            pipeline_counts = {
                "Applied": 0,
                "Screening": 0,
                "Interview": 0,
                "Trade Test": 0,
                "Medical": 0,
                "Visa Processing": 0,
                "Ticketing": 0,
                "Onboarding": 0,
                "Deployment": 0,
                "Completed": 0,
            }

            for row in cursor.fetchall():
                if row.status in pipeline_counts:
                    pipeline_counts[row.status] = int(row.status_count)

            cursor.execute(
                """
                SELECT TOP (1)
                    o.name
                FROM dbo.organizations AS o
                WHERE o.id = CONVERT(uniqueidentifier, ?)
                  AND o.status = N'active'
                ORDER BY o.name
                """,
                organization_id,
            )
            organization_row = cursor.fetchone()

            organization_name = (
                str(organization_row.name)
                if organization_row is not None
                else None
            )

            return EmployerDashboard(
                employer_name=employer_name,
                organization_name=organization_name,
                stats=EmployerDashboardStats(
                    active_jobs=active_jobs,
                    new_applications=new_applications,
                    candidates_pipeline=candidates_pipeline,
                    interviews_upcoming=interviews_upcoming,
                ),
                pipeline=EmployerPipeline(
                    applied=pipeline_counts["Applied"],
                    screening=pipeline_counts["Screening"],
                    interview=pipeline_counts["Interview"],
                    trade_test=pipeline_counts["Trade Test"],
                    medical=pipeline_counts["Medical"],
                    visa_processing=pipeline_counts["Visa Processing"],
                    ticketing=pipeline_counts["Ticketing"],
                    onboarding=pipeline_counts["Onboarding"],
                    deployment=pipeline_counts["Deployment"],
                    completed=pipeline_counts["Completed"],
                ),
            )
