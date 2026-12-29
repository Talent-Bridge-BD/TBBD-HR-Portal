import base64
import json

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import services.local_auth as local_auth
from api import job_compensation


def make_request(headers=None):
    encoded_headers = [
        (key.lower().encode(), value.encode())
        for key, value in (headers or {}).items()
    ]

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/test",
        "raw_path": b"/test",
        "query_string": b"",
        "headers": encoded_headers,
        "server": ("testserver", 443),
        "client": ("testclient", 12345),
    }
    return Request(scope)


def easy_auth_headers():
    principal = {
        "claims": [
            {"typ": "tid", "val": "candidate-tenant"},
            {"typ": "name", "val": "Candidate User"},
        ]
    }
    encoded = base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("ascii")

    return {
        "X-MS-CLIENT-PRINCIPAL-ID": "candidate-user-id",
        "X-MS-CLIENT-PRINCIPAL": encoded,
        "X-MS-CLIENT-PRINCIPAL-NAME": "candidate@example.test",
    }



def test_easy_auth_prefers_preferred_username_over_display_name():
    principal = {
        "claims": [
            {"typ": "tid", "val": "candidate-tenant"},
            {"typ": "name", "val": "TBBD External Candidate"},
            {"typ": "preferred_username", "val": "moazzem900@outlook.com"},
        ]
    }
    encoded = base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("ascii")
    headers = {
        "X-MS-CLIENT-PRINCIPAL-ID": "candidate-user-id",
        "X-MS-CLIENT-PRINCIPAL": encoded,
        "X-MS-CLIENT-PRINCIPAL-NAME": "TBBD External Candidate",
    }

    result = local_auth._get_easy_auth_principal(make_request(headers))

    assert result["email"] == "moazzem900@outlook.com"
    assert result["name"] == "TBBD External Candidate"
    assert result["id"] == "candidate-user-id"


def test_easy_auth_does_not_treat_display_name_as_email():
    principal = {
        "claims": [
            {"typ": "tid", "val": "candidate-tenant"},
            {"typ": "name", "val": "TBBD External Candidate"},
        ]
    }
    encoded = base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("ascii")
    headers = {
        "X-MS-CLIENT-PRINCIPAL-ID": "candidate-user-id",
        "X-MS-CLIENT-PRINCIPAL": encoded,
        "X-MS-CLIENT-PRINCIPAL-NAME": "TBBD External Candidate",
    }

    result = local_auth._get_easy_auth_principal(make_request(headers))

    assert result["email"] is None
    assert result["name"] == "TBBD External Candidate"


def test_valid_bearer_takes_precedence_over_easy_auth(monkeypatch):
    workforce_principal = {
        "id": "workforce-user-id",
        "email": "staff@example.test",
    }

    monkeypatch.setattr(
        local_auth,
        "_get_entra_principal",
        lambda request: workforce_principal,
    )

    def unexpected_easy_auth_call(request):
        pytest.fail("Easy Auth must not override a supplied Bearer token")

    monkeypatch.setattr(
        local_auth,
        "_get_easy_auth_principal",
        unexpected_easy_auth_call,
    )

    headers = {
        **easy_auth_headers(),
        "Authorization": "Bearer workforce-token",
    }

    assert local_auth.get_request_principal(make_request(headers)) == (
        workforce_principal
    )


def test_invalid_bearer_never_falls_back_to_easy_auth(monkeypatch):
    monkeypatch.setattr(
        local_auth,
        "_get_entra_principal",
        lambda request: None,
    )

    def unexpected_easy_auth_call(request):
        pytest.fail("Invalid Bearer token must not fall back to Easy Auth")

    monkeypatch.setattr(
        local_auth,
        "_get_easy_auth_principal",
        unexpected_easy_auth_call,
    )

    headers = {
        **easy_auth_headers(),
        "Authorization": "Bearer invalid-token",
    }

    assert local_auth.get_request_principal(make_request(headers)) is None


@pytest.mark.parametrize(
    "authorization",
    [
        "Bearer",
        "Bearer   ",
        "Basic credentials",
        "InvalidHeader",
    ],
)
def test_malformed_or_unsupported_authorization_never_falls_back(
    monkeypatch,
    authorization,
):
    def unexpected_easy_auth_call(request):
        pytest.fail("Authorization header must prevent cookie fallback")

    monkeypatch.setattr(
        local_auth,
        "_get_easy_auth_principal",
        unexpected_easy_auth_call,
    )

    request = make_request({
        **easy_auth_headers(),
        "Authorization": authorization,
    })

    assert local_auth.get_request_principal(request) is None


def test_easy_auth_is_used_when_authorization_header_is_absent(monkeypatch):
    candidate_principal = {
        "id": "candidate-user-id",
        "email": "candidate@example.test",
    }

    monkeypatch.setattr(
        local_auth,
        "_get_easy_auth_principal",
        lambda request: candidate_principal,
    )

    def unexpected_bearer_call(request):
        pytest.fail("No Bearer token was supplied")

    monkeypatch.setattr(
        local_auth,
        "_get_entra_principal",
        unexpected_bearer_call,
    )

    assert local_auth.get_request_principal(
        make_request(easy_auth_headers())
    ) == candidate_principal


def test_no_credentials_returns_no_principal(monkeypatch):
    monkeypatch.setattr(
        local_auth,
        "_get_easy_auth_principal",
        lambda request: None,
    )

    assert local_auth.get_request_principal(make_request()) is None


def test_job_compensation_uses_shared_principal_resolver(monkeypatch):
    workforce_principal = {
        "id": "workforce-user-id",
        "claims": [
            {
                "typ": "groups",
                "val": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
            },
        ],
    }

    membership_lookup = []

    monkeypatch.setattr(
        job_compensation,
        "get_request_principal",
        lambda request: workforce_principal,
    )
    monkeypatch.setattr(
        job_compensation._organization_repository,
        "get_active_memberships",
        lambda user_id: membership_lookup.append(user_id) or [],
    )

    context = job_compensation.get_job_compensation_authorization_context(
        make_request({"Authorization": "Bearer workforce-token"})
    )

    assert "Administrator" in context.roles
    assert membership_lookup == ["workforce-user-id"]


def test_job_compensation_rejects_missing_shared_principal(monkeypatch):
    monkeypatch.setattr(
        job_compensation,
        "get_request_principal",
        lambda request: None,
    )

    with pytest.raises(HTTPException) as exc:
        job_compensation.get_job_compensation_authorization_context(
            make_request()
        )

    assert exc.value.status_code == 401


def test_external_employer_manager_group_validator():
    expected_group = (
        local_auth.TBBD_EXTERNAL_EMPLOYER_MANAGERS_GROUP_ID
    )

    assert local_auth.has_external_employer_manager_group({
        "groups": [expected_group],
    }) is True

    assert local_auth.has_external_employer_manager_group({
        "claims": [
            {"typ": "groups", "val": expected_group},
        ],
    }) is True

    assert local_auth.has_external_employer_manager_group({
        "groups": [],
        "claims": [],
    }) is False

    assert local_auth.has_external_employer_manager_group({
        "groups": ["a077456c-488f-4c99-a782-8f96ae1f0360"],
    }) is False

    assert local_auth.has_external_employer_manager_group(None) is False


def test_easy_auth_normalizes_employer_external_id_claims():
    principal_data = {
        "claims": [
            {
                "typ": "http://schemas.microsoft.com/identity/claims/tenantid",
                "val": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
            },
            {
                "typ": "http://schemas.microsoft.com/identity/claims/objectidentifier",
                "val": "external-employer-object-001",
            },
            {
                "typ": "aud",
                "val": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
            },
            {
                "typ": "groups",
                "val": local_auth.TBBD_EXTERNAL_EMPLOYER_MANAGERS_GROUP_ID,
            },
        ]
    }
    encoded = base64.b64encode(
        json.dumps(principal_data).encode("utf-8")
    ).decode("ascii")

    result = local_auth._get_easy_auth_principal(
        make_request({
            "X-MS-CLIENT-PRINCIPAL-ID": "external-employer-object-001",
            "X-MS-CLIENT-PRINCIPAL": encoded,
        })
    )

    assert result["tenant_id"] == local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID
    assert result["object_id"] == "external-employer-object-001"
    assert result["audiences"] == [
        local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID
    ]
    assert local_auth.is_employer_external_principal(result) is True
    assert local_auth.has_external_employer_manager_group(result) is True


def test_employer_external_principal_accepts_valid_standard_claims():
    principal = {
        "tenant_id": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        "object_id": "external-employer-object-002",
        "audiences": [local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID],
    }

    assert local_auth.is_employer_external_principal(principal) is True


def test_employer_external_principal_rejects_wrong_tenant():
    principal = {
        "tenant_id": local_auth.TBBD_TENANT_ID,
        "object_id": "external-employer-object-003",
        "audiences": [local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID],
    }

    assert local_auth.is_employer_external_principal(principal) is False


def test_employer_external_principal_rejects_wrong_audience():
    principal = {
        "tenant_id": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        "object_id": "external-employer-object-004",
        "audiences": [local_auth.TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID],
    }

    assert local_auth.is_employer_external_principal(principal) is False


def test_employer_external_principal_rejects_missing_object_id():
    principal = {
        "tenant_id": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        "object_id": None,
        "audiences": [local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID],
    }

    assert local_auth.is_employer_external_principal(principal) is False


def test_employer_external_principal_rejects_missing_audience():
    principal = {
        "tenant_id": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        "object_id": "external-employer-object-005",
        "audiences": [],
    }

    assert local_auth.is_employer_external_principal(principal) is False


def test_entra_principal_preserves_validated_delegated_scope(monkeypatch):
    class FakeSigningKey:
        key = "test-signing-key"

    class FakeJWKClient:
        def __init__(self, url):
            pass

        def get_signing_key_from_jwt(self, token):
            return FakeSigningKey()

    monkeypatch.setattr(
        local_auth.jwt,
        "PyJWKClient",
        FakeJWKClient,
    )
    monkeypatch.setattr(
        local_auth.jwt,
        "decode",
        lambda *args, **kwargs: {
            "oid": "test-object-id",
            "tid": local_auth.TBBD_TENANT_ID,
            "scp": "access_as_user User.Read",
        },
    )

    request = make_request({"Authorization": "Bearer test-token"})
    principal = local_auth._get_entra_principal(request)

    assert principal is not None
    assert {
        "typ": "scp",
        "val": "access_as_user User.Read",
    } in principal["claims"]


def test_easy_auth_extracts_candidate_portal_identity():
    principal = {
        "claims": [
            {
                "typ": "tid",
                "val": local_auth.TBBD_EXTERNAL_ID_TENANT_ID,
            },
            {
                "typ": "aud",
                "val": local_auth.TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID,
            },
            {
                "typ": "preferred_username",
                "val": "candidate@example.test",
            },
            {
                "typ": "name",
                "val": "TBBD External Candidate",
            },
        ]
    }

    encoded = base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("ascii")

    headers = {
        "X-MS-CLIENT-PRINCIPAL-ID": "candidate-user-id",
        "X-MS-CLIENT-PRINCIPAL": encoded,
        "X-MS-CLIENT-PRINCIPAL-NAME": "TBBD External Candidate",
    }

    result = local_auth._get_easy_auth_principal(make_request(headers))

    assert result["id"] == "candidate-user-id"
    assert result["tenant_id"] == local_auth.TBBD_EXTERNAL_ID_TENANT_ID
    assert local_auth.TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID in result["audiences"]
    assert result["email"] == "candidate@example.test"
