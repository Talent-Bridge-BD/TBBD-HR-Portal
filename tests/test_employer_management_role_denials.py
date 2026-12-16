import pytest
from fastapi import HTTPException

from api import interview, hiring, job_compensation


class FakeOrganizationRepository:
    def __init__(self, fail_on_lookup=False):
        self.calls = []
        self.fail_on_lookup = fail_on_lookup

    def get_active_memberships(self, user_id):
        self.calls.append(user_id)
        if self.fail_on_lookup:
            raise AssertionError("Membership lookup should not occur")
        return []


@pytest.mark.parametrize(
    ("module", "helper", "expected_detail"),
    [
        (
            interview,
            interview.get_interview_authorization_context,
            "Employer management role is required",
        ),
        (
            hiring,
            hiring.get_hiring_authorization_context,
            "Employer management role is required",
        ),
        (
            job_compensation,
            job_compensation.get_job_compensation_authorization_context,
            "Recruitment management role is required",
        ),
    ],
)
def test_ordinary_employer_is_denied_management_authorization(
    monkeypatch, module, helper, expected_detail
):
    principal = {
        "id": "employer-001",
        "roles": ["Employer"],
        "claims": [],
    }
    organization_repository = FakeOrganizationRepository(
        fail_on_lookup=(module is job_compensation)
    )

    monkeypatch.setattr(
        module, "get_request_principal", lambda request: principal
    )
    monkeypatch.setattr(
        module, "resolve_employer_principal", lambda value: value
    )
    monkeypatch.setattr(
        module, "_organization_repository", organization_repository
    )

    with pytest.raises(HTTPException) as exc_info:
        helper(None)

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == expected_detail

    if module is job_compensation:
        assert organization_repository.calls == []
    else:
        assert organization_repository.calls == ["employer-001"]
