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


def make_easy_auth_request(
    principal,
    header_name="TBBD External Candidate",
    principal_id="external-subject-001",
):
    encoded = base64.b64encode(
        json.dumps(principal).encode("utf-8")
    ).decode("ascii")

    return make_request({
        "X-MS-CLIENT-PRINCIPAL-ID": principal_id,
        "X-MS-CLIENT-PRINCIPAL-NAME": header_name,
        "X-MS-CLIENT-PRINCIPAL": encoded,
    })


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


# Easy Auth identity and email handling


def test_easy_auth_uses_email_claim_instead_of_display_name():
    request = make_easy_auth_request({
        "claims": [
            {"typ": "name", "val": "TBBD External Candidate"},
            {"typ": "preferred_username", "val": "candidate@example.test"},
        ]
    })

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["id"] == "external-subject-001"
    assert principal["email"] == "candidate@example.test"
    assert principal["name"] == "TBBD External Candidate"


def test_easy_auth_uses_email_header_as_fallback():
    request = make_easy_auth_request(
        {"claims": [{"typ": "name", "val": "Test Candidate"}]},
        header_name="candidate@example.test",
    )

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["email"] == "candidate@example.test"


def test_easy_auth_does_not_use_display_name_as_email():
    request = make_easy_auth_request(
        {"claims": [{"typ": "name", "val": "Test Candidate"}]},
    )

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["email"] == ""
    assert principal["id"] == "external-subject-001"


def test_easy_auth_extracts_roles_and_groups_from_claims():
    request = make_easy_auth_request({
        "claims": [
            {"typ": "roles", "val": "Administrator"},
            {
                "typ": "groups",
                "val": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
            },
            {"typ": "name", "val": "Admin TBBD"},
            {"typ": "preferred_username", "val": "admin@example.test"},
        ]
    })

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["roles"] == ["Administrator"]
    assert principal["groups"] == [
        "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"
    ]


def test_easy_auth_preserves_existing_roles_and_groups_without_duplicates():
    request = make_easy_auth_request({
        "roles": ["Administrator"],
        "groups": ["group-001"],
        "claims": [
            {"typ": "roles", "val": "Administrator"},
            {"typ": "roles", "val": "HR Manager"},
            {"typ": "groups", "val": "group-001"},
            {"typ": "groups", "val": "group-002"},
        ]
    })

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["roles"] == ["Administrator", "HR Manager"]
    assert principal["groups"] == ["group-001", "group-002"]


def test_easy_auth_returns_none_when_required_headers_are_missing():
    assert local_auth._get_easy_auth_principal(make_request()) is None


def test_easy_auth_rejects_malformed_principal():
    request = make_request({
        "X-MS-CLIENT-PRINCIPAL-ID": "external-subject-001",
        "X-MS-CLIENT-PRINCIPAL": "not-valid-base64-json",
    })

    assert local_auth._get_easy_auth_principal(request) is None


def test_easy_auth_normalizes_singular_and_uri_qualified_role_group_claims():
    request = make_easy_auth_request({
        "claims": [
            {"typ": "role", "val": "Administrator"},
            {
                "typ": "http://schemas.microsoft.com/ws/2008/06/identity/claims/role",
                "val": "HR Manager",
            },
            {
                "typ": "http://schemas.microsoft.com/identity/claims/group",
                "val": "group-001",
            },
            {
                "typ": "http://schemas.microsoft.com/identity/claims/groups",
                "val": "group-002",
            },
            {"typ": "roles", "val": "Administrator"},
            {"typ": "groups", "val": "group-001"},
        ]
    })

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["roles"] == ["Administrator", "HR Manager"]
    assert principal["groups"] == ["group-001", "group-002"]


@pytest.mark.parametrize(
    "tenant_claim_type,object_claim_type",
    [
        ("tid", "oid"),
        (
            "http://schemas.microsoft.com/identity/claims/tenantid",
            "http://schemas.microsoft.com/identity/claims/objectidentifier",
        ),
    ],
)
def test_easy_auth_extracts_external_identity_claims(
    tenant_claim_type,
    object_claim_type,
):
    request = make_easy_auth_request({
        "claims": [
            {
                "typ": tenant_claim_type,
                "val": "c8573333-aad0-4a28-8e40-c20e17989f61",
            },
            {
                "typ": object_claim_type,
                "val": "eb8a4b47-312c-44fd-a6e2-e968c20351da",
            },
            {
                "typ": "aud",
                "val": "d5079e97-35ed-47cb-8f20-3f86875751a4",
            },
        ]
    })

    principal = local_auth._get_easy_auth_principal(request)

    assert principal["tenant_id"] == (
        "c8573333-aad0-4a28-8e40-c20e17989f61"
    )
    assert principal["object_id"] == (
        "eb8a4b47-312c-44fd-a6e2-e968c20351da"
    )
    assert principal["audiences"] == [
        "d5079e97-35ed-47cb-8f20-3f86875751a4"
    ]


# Authentication-session precedence and fallback protection


def test_valid_bearer_takes_precedence_over_easy_auth(monkeypatch):
    workforce_principal = {
        "id": "workforce-user-id",
        "email": "staff@example.test",
    }

    monkeypatch.setattr(
        local_auth,
        "_get_candidate_external_id_principal",
        lambda request: None,
    )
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
        "_get_candidate_external_id_principal",
        lambda request: None,
    )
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


# Shared authorization integration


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


# Employer External ID group validation


def test_external_employer_manager_group_validator():
    valid_principal = {
        "tenant_id": local_auth.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        "object_id": "external-employer-object-id",
        "audiences": [
            local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
        ],
    }
    expected_group = (
        local_auth.TBBD_EXTERNAL_EMPLOYER_MANAGERS_GROUP_ID
    )

    assert local_auth.has_external_employer_manager_group({
        **valid_principal,
        "groups": [expected_group],
    }) is True

    assert local_auth.has_external_employer_manager_group({
        **valid_principal,
        "claims": [
            {"typ": "groups", "val": expected_group},
        ],
    }) is True

    assert local_auth.has_external_employer_manager_group({
        **valid_principal,
        "groups": [],
        "claims": [],
    }) is False

    assert local_auth.has_external_employer_manager_group({
        **valid_principal,
        "groups": ["a077456c-488f-4c99-a782-8f96ae1f0360"],
    }) is False

    assert local_auth.has_external_employer_manager_group(None) is False

    invalid_tenant = {
        **valid_principal,
        "tenant_id": "incorrect-tenant-id",
        "groups": [expected_group],
    }
    assert local_auth.has_external_employer_manager_group(
        invalid_tenant
    ) is False


@pytest.mark.parametrize(
    "tenant_id, expected_valid",
    [
        (local_auth.TBBD_TENANT_ID, True),
        ("c8573333-aad0-4a28-8e40-c20e17989f61", False),
    ],
)
def test_entra_principal_rejects_tokens_from_other_tenants(
    monkeypatch,
    tenant_id,
    expected_valid,
):
    class FakeSigningKey:
        key = "test-signing-key"

    class FakeJWKClient:
        def __init__(self, url):
            self.url = url

        def get_signing_key_from_jwt(self, token):
            return FakeSigningKey()

    claims = {
        "tid": tenant_id,
        "oid": "test-workforce-object-id",
        "aud": local_auth.TBBD_CLIENT_ID,
        "iss": local_auth.ENTRA_ISSUER,
        "groups": ["2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"],
        "roles": [],
        "scp": "access_as_user",
    }

    monkeypatch.setattr(
        local_auth.jwt,
        "PyJWKClient",
        FakeJWKClient,
    )
    monkeypatch.setattr(
        local_auth.jwt,
        "decode",
        lambda *args, **kwargs: claims,
    )

    request = make_request({
        "Authorization": "Bearer test-workforce-token",
    })

    principal = local_auth._get_entra_principal(request)

    assert (principal is not None) is expected_valid

    if expected_valid:
        assert principal["id"] == "test-workforce-object-id"
        assert principal["tenant_id"] == local_auth.TBBD_TENANT_ID
        assert principal["groups"] == [
            "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66"
        ]
        assert principal["roles"] == []
        assert {
            "typ": "scp",
            "val": "access_as_user",
        } in principal["claims"]
