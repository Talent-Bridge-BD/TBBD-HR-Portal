from services.authorization import (
    AUTHORIZATION_GROUPS,
    build_authorization_context_from_principal,
)


def test_scalar_role_and_group_are_normalized():
    context = build_authorization_context_from_principal(
        {
            "id": "user-1",
            "roles": "HR Manager",
            "groups": AUTHORIZATION_GROUPS["Administrator"],
        },
        [],
    )
    assert "HR Manager" in context.roles
    assert "Administrator" in context.roles
    assert context.is_global_administrator


def test_namespaced_claim_types_are_normalized():
    context = build_authorization_context_from_principal(
        {
            "id": "user-2",
            "claims": [
                {"typ": "HTTP://schemas.example/role", "val": "HR Manager"},
                {
                    "typ": "http://schemas.example/groups",
                    "val": AUTHORIZATION_GROUPS["Employer Manager"],
                },
            ],
        },
        [],
    )
    assert "HR Manager" in context.roles
    assert "Employer Manager" in context.roles


def test_malformed_claims_are_ignored():
    context = build_authorization_context_from_principal(
        {
            "id": "user-3",
            "roles": 42,
            "claims": [
                None,
                "invalid",
                {},
                {"typ": "roles", "val": ""},
                {"typ": "groups", "val": None},
            ],
        },
        [],
    )
    assert context.roles == frozenset()
    assert not context.is_global_administrator


def test_non_dictionary_principal_is_handled():
    context = build_authorization_context_from_principal(None, [])
    assert context.user_id == ""
    assert context.roles == frozenset()
    assert context.organization_ids == frozenset()


def test_candidate_group_is_not_a_role_mapping():
    assert "Candidate" not in AUTHORIZATION_GROUPS
