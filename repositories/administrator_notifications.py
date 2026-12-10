from __future__ import annotations

import os
import struct

from azure.identity import AzureCliCredential, DefaultAzureCredential
import pyodbc


class AdministratorNotificationRepository:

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

    def _connection(self):
        token = self.credential.get_token(
            self.SQL_SCOPE
        ).token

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


    def get_email_settings(self):

        with self._connection() as connection:

            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT TOP 1
                    id,
                    provider,
                    sender_address,
                    sender_name,
                    is_active,
                    created_at,
                    updated_at
                FROM dbo.notification_email_settings
                ORDER BY created_at DESC
                """
            )

            row = cursor.fetchone()

            if not row:
                return None

            return {
                "id": str(row.id),
                "provider": row.provider,
                "sender_address": row.sender_address,
                "sender_name": row.sender_name,
                "is_active": bool(row.is_active),
                "created_at": row.created_at,
                "updated_at": row.updated_at,
            }


    def list_templates(self):

        with self._connection() as connection:

            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT
                    id,
                    template_code,
                    name,
                    event_type,
                    subject,
                    html_body,
                    is_active,
                    created_at,
                    updated_at
                FROM dbo.notification_templates
                ORDER BY created_at DESC
                """
            )

            rows = cursor.fetchall()

            return [
                {
                    "id": str(row.id),
                    "template_code": row.template_code,
                    "name": row.name,
                    "event_type": row.event_type,
                    "subject": row.subject,
                    "html_body": row.html_body,
                    "is_active": bool(row.is_active),
                    "created_at": row.created_at,
                    "updated_at": row.updated_at,
                }
                for row in rows
            ]


    def count_templates(self) -> int:
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM dbo.notification_templates
                """
            )
            return int(cursor.fetchone()[0] or 0)

    def get_delivery_status_counts(self, days: int = 30) -> dict:
        days = max(1, min(int(days), 3650))
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT
                    UPPER(LTRIM(RTRIM(status))) AS delivery_status,
                    COUNT(*) AS delivery_count
                FROM dbo.notification_delivery_logs
                WHERE created_at >= DATEADD(
                    DAY, ?, SYSUTCDATETIME()
                )
                GROUP BY UPPER(LTRIM(RTRIM(status)))
                """,
                -days,
            )

            result = {
                "sent": 0,
                "failed": 0,
                "pending": 0,
                "total": 0,
            }

            for row in cursor.fetchall():
                status = str(row.delivery_status or "").strip().lower()
                count = int(row.delivery_count or 0)
                result["total"] += count

                if status in {"sent", "failed", "pending"}:
                    result[status] += count

            return result

    def update_template(self, template_id, subject: str, html_body: str):
        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE dbo.notification_templates SET subject = ?, html_body = ?, updated_at = SYSUTCDATETIME() OUTPUT INSERTED.id WHERE id = ?",
                (subject, html_body, template_id),
            )
            row = cursor.fetchone()
            connection.commit()
            return str(row.id) if row else None

    def list_delivery_logs(self, limit: int = 100):

        with self._connection() as connection:

            cursor = connection.cursor()

            cursor.execute(
                """
                SELECT TOP (?)
                    id,
                    notification_id,
                    recipient,
                    channel,
                    status,
                    error_message,
                    sent_at,
                    created_at
                FROM dbo.notification_delivery_logs
                ORDER BY created_at DESC
                """,
                limit,
            )

            rows = cursor.fetchall()

            return [
                {
                    "id": str(row.id),
                    "notification_id": (
                        str(row.notification_id)
                        if row.notification_id
                        else None
                    ),
                    "recipient": row.recipient,
                    "channel": row.channel,
                    "status": row.status,
                    "error_message": row.error_message,
                    "sent_at": row.sent_at,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    def get_dashboard_metrics(self, days: int = 30) -> dict:
        """Return aggregate notification metrics without recipient data."""
        days = max(1, min(int(days), 365))

        with self._connection() as connection:
            cursor = connection.cursor()
            cursor.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM dbo.notification_templates)
                        AS template_count,
                    COALESCE(SUM(
                        CASE WHEN UPPER(LTRIM(RTRIM(status))) = 'SENT'
                        THEN 1 ELSE 0 END
                    ), 0) AS sent_count,
                    COALESCE(SUM(
                        CASE WHEN UPPER(LTRIM(RTRIM(status))) = 'FAILED'
                        THEN 1 ELSE 0 END
                    ), 0) AS failed_count,
                    COALESCE(SUM(
                        CASE WHEN UPPER(LTRIM(RTRIM(status))) = 'PENDING'
                        THEN 1 ELSE 0 END
                    ), 0) AS pending_count
                FROM dbo.notification_delivery_logs
                WHERE created_at >= DATEADD(day, ?, SYSUTCDATETIME())
                """,
                -days,
            )
            row = cursor.fetchone()

            return {
                "templates": int(row.template_count or 0),
                "delivery_status": {
                    "sent": int(row.sent_count or 0),
                    "failed": int(row.failed_count or 0),
                    "pending": int(row.pending_count or 0),
                },
            }


    def create_delivery_log(
        self,
        recipient: str,
        channel: str,
        status: str,
        notification_id=None,
    ):
        with self._connection() as connection:
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO dbo.notification_delivery_logs
                (
                    notification_id,
                    recipient,
                    channel,
                    status
                )
                OUTPUT INSERTED.id
                VALUES
                (?, ?, ?, ?)
                """,
                (
                    notification_id,
                    recipient,
                    channel,
                    status,
                ),
            )

            delivery_id = cursor.fetchone()[0]

            connection.commit()

            return {
                "id": str(delivery_id),
                "status": "created",
                "recipient": recipient,
            }


    def update_delivery_status(
        self,
        delivery_id,
        status,
        error_message=None,
    ):
        with self._connection() as connection:
            cursor = connection.cursor()

            cursor.execute(
                """
                UPDATE dbo.notification_delivery_logs
                SET
                    status = ?,
                    error_message = ?,
                    sent_at = CASE
                        WHEN ? = 'SENT'
                        THEN SYSUTCDATETIME()
                        ELSE sent_at
                    END
                WHERE id = ?
                """,
                (
                    status,
                    error_message,
                    status,
                    delivery_id,
                ),
            )

            connection.commit()
