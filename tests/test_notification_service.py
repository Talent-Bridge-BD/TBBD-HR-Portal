from unittest.mock import Mock

import services.notification_service as notification_service


class FakeRepository:
    def __init__(self):
        self.updates = []
        self.created_log = None

    def list_templates(self):
        return [
            {
                "event_type": "INTERVIEW_SCHEDULED",
                "is_active": True,
                "subject": "Interview for {{candidate_name}}",
                "html_body": "<p>Hello {{candidate_name}}</p>",
            }
        ]

    def create_delivery_log(
        self, recipient, channel, status, notification_id=None
    ):
        self.created_log = {
            "id": "delivery-test-001",
            "recipient": recipient,
            "channel": channel,
            "status": status,
            "notification_id": notification_id,
        }
        return self.created_log

    def update_delivery_status(
        self, delivery_id, status, error_message=None
    ):
        self.updates.append(
            {
                "delivery_id": delivery_id,
                "status": status,
                "error_message": error_message,
            }
        )


class FakePoller:
    def __init__(self, result=None):
        self._result = result or {"status": "Succeeded"}

    def result(self):
        return self._result


class FakeEmailClient:
    def __init__(self, result=None, error=None):
        self.result_data = result
        self.error = error
        self.message = None

    def begin_send(self, message):
        self.message = message
        if self.error:
            raise self.error
        return FakePoller(self.result_data)


def configure_service(monkeypatch, repository, email_client):
    monkeypatch.setattr(
        notification_service,
        "AdministratorNotificationRepository",
        lambda: repository,
    )
    monkeypatch.setattr(
        notification_service.EmailClient,
        "from_connection_string",
        lambda connection_string: email_client,
    )


def test_notification_service_initializes_without_email_configuration(
    monkeypatch,
):
    monkeypatch.delenv("AZURE_COMMUNICATION_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("ACS_EMAIL_CONNECTION_STRING", raising=False)

    repository = FakeRepository()
    monkeypatch.setattr(
        notification_service,
        "AdministratorNotificationRepository",
        lambda: repository,
    )

    service = notification_service.NotificationService()

    assert service.email_client is None


def test_missing_email_configuration_records_failed_delivery(monkeypatch):
    monkeypatch.delenv("AZURE_COMMUNICATION_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("ACS_EMAIL_CONNECTION_STRING", raising=False)

    repository = FakeRepository()
    configure_service(monkeypatch, repository, FakeEmailClient())

    service = notification_service.NotificationService()
    result = service.send_notification(
        event_type="INTERVIEW_SCHEDULED",
        recipient="candidate@example.test",
        subject_data={"candidate_name": "Test Candidate"},
    )

    assert result["status"] == "FAILED"
    assert repository.created_log["status"] == "PENDING"
    assert repository.updates == [
        {
            "delivery_id": "delivery-test-001",
            "status": "FAILED",
            "error_message": "AZURE_COMMUNICATION_CONNECTION_STRING missing",
        }
    ]


def test_send_notification_records_success_and_renders_html(monkeypatch):
    monkeypatch.setenv(
        "AZURE_COMMUNICATION_CONNECTION_STRING",
        "mock-azure-connection",
    )
    monkeypatch.delenv("ACS_EMAIL_CONNECTION_STRING", raising=False)

    repository = FakeRepository()
    email_client = FakeEmailClient()
    configure_service(monkeypatch, repository, email_client)

    service = notification_service.NotificationService()
    result = service.send_notification(
        event_type="INTERVIEW_SCHEDULED",
        recipient="candidate@example.test",
        subject_data={"candidate_name": "<Test Candidate>"},
    )

    assert result["status"] == "SENT"
    assert result["id"] == "delivery-test-001"
    assert email_client.message["content"]["subject"] == (
        "Interview for <Test Candidate>"
    )
    assert email_client.message["content"]["html"] == (
        "<p>Hello &lt;Test Candidate&gt;</p>"
    )
    assert email_client.message["content"]["plainText"] == (
        "Hello <Test Candidate>"
    )
    assert repository.updates == [
        {
            "delivery_id": "delivery-test-001",
            "status": "SENT",
            "error_message": None,
        }
    ]


def test_send_notification_supports_legacy_acs_connection_string(monkeypatch):
    monkeypatch.delenv("AZURE_COMMUNICATION_CONNECTION_STRING", raising=False)
    monkeypatch.setenv(
        "ACS_EMAIL_CONNECTION_STRING",
        "legacy-acs-connection",
    )

    repository = FakeRepository()
    email_client = FakeEmailClient()
    configure_service(monkeypatch, repository, email_client)

    service = notification_service.NotificationService()
    result = service.send_notification(
        event_type="INTERVIEW_SCHEDULED",
        recipient="candidate@example.test",
        subject_data={"candidate_name": "Test Candidate"},
    )

    assert result["status"] == "SENT"
    assert email_client.message is not None


def test_send_notification_records_provider_failure(monkeypatch):
    monkeypatch.setenv(
        "AZURE_COMMUNICATION_CONNECTION_STRING",
        "mock-azure-connection",
    )
    monkeypatch.delenv("ACS_EMAIL_CONNECTION_STRING", raising=False)

    repository = FakeRepository()
    email_client = FakeEmailClient(
        error=RuntimeError("Simulated provider failure")
    )
    configure_service(monkeypatch, repository, email_client)

    service = notification_service.NotificationService()
    result = service.send_notification(
        event_type="INTERVIEW_SCHEDULED",
        recipient="candidate@example.test",
        subject_data={"candidate_name": "Test Candidate"},
    )

    assert result["status"] == "FAILED"
    assert repository.updates == [
        {
            "delivery_id": "delivery-test-001",
            "status": "FAILED",
            "error_message": "Simulated provider failure",
        }
    ]
