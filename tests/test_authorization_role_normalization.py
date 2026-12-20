from types import SimpleNamespace

from services.authorization import build_authorization_context


def test_employer_manager_role_aliases_collapse_to_one_canonical_role():
    user_id = "11b262fd-ca4c-4b7a-9035-69261eb72cc9"
    organization_id = "005f50d3-26ab-f111-9b32-000d3ac9134a"

    membership = SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role="Employer Manager",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles={"Employer.Manager", "Employer Manager"},
        memberships=[membership],
    )

    assert context.roles == frozenset({"Employer Manager"})
    assert context.organization_ids == frozenset({organization_id})
    assert not context.is_global_administrator


def test_role_normalization_preserves_other_roles():
    context = build_authorization_context(
        user_id="test-user",
        roles={"Administrator", "Candidate", "HR Manager"},
        memberships=[],
    )

    assert context.roles == frozenset({
        "Administrator",
        "Candidate",
        "HR Manager",
    })
    assert context.is_global_administrator


def test_active_employer_membership_grants_only_standard_employer_scope():
    user_id = "employer-user-001"
    organization_id = "employer-org-001"
    membership = SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role="Employer",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles=set(),
        memberships=[membership],
    )

    assert context.roles == frozenset({"Employer"})
    assert context.organization_ids == frozenset({organization_id})
    assert not context.is_global_administrator


def test_employer_alias_normalizes_to_standard_employer():
    user_id = "employer-user-002"
    organization_id = "employer-org-002"
    membership = SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role="Employer",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles={"employer"},
        memberships=[membership],
    )

    assert context.roles == frozenset({"Employer"})
    assert context.organization_ids == frozenset({organization_id})


def test_inactive_employer_membership_does_not_grant_employer_role_or_scope():
    user_id = "employer-user-003"
    membership = SimpleNamespace(
        user_id=user_id,
        organization_id="employer-org-003",
        role="Employer",
        status="inactive",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles=set(),
        memberships=[membership],
    )

    assert context.roles == frozenset()
    assert context.organization_ids == frozenset()


def test_another_users_employer_membership_does_not_grant_access():
    user_id = "employer-user-004"
    membership = SimpleNamespace(
        user_id="different-user",
        organization_id="employer-org-004",
        role="Employer",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles=set(),
        memberships=[membership],
    )

    assert context.roles == frozenset()
    assert context.organization_ids == frozenset()


def test_employer_membership_does_not_grant_employer_manager_role():
    user_id = "employer-user-005"
    organization_id = "employer-org-005"
    membership = SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role="Employer",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles=set(),
        memberships=[membership],
    )

    assert "Employer" in context.roles
    assert "Employer Manager" not in context.roles
    assert context.organization_ids == frozenset({organization_id})
    assert not context.is_global_administrator


def test_active_employee_membership_grants_only_employee_organization_scope():
    user_id = "employee-user-001"
    organization_id = "employee-org-001"
    membership = SimpleNamespace(
        user_id=user_id,
        organization_id=organization_id,
        role="Employee",
        status="active",
    )

    context = build_authorization_context(
        user_id=user_id,
        roles=set(),
        memberships=[membership],
    )

    assert context.roles == frozenset({"Employee"})
    assert context.organization_ids == frozenset({organization_id})
    assert not context.is_global_administrator


def test_inactive_employee_membership_grants_no_employee_access():
    membership = SimpleNamespace(
        user_id="employee-user-002",
        organization_id="employee-org-002",
        role="Employee",
        status="inactive",
    )

    context = build_authorization_context(
        user_id="employee-user-002",
        roles=set(),
        memberships=[membership],
    )

    assert "Employee" not in context.roles
    assert context.organization_ids == frozenset()


def test_another_users_employee_membership_grants_no_access():
    membership = SimpleNamespace(
        user_id="different-employee",
        organization_id="employee-org-003",
        role="Employee",
        status="active",
    )

    context = build_authorization_context(
        user_id="employee-user-003",
        roles=set(),
        memberships=[membership],
    )

    assert "Employee" not in context.roles
    assert context.organization_ids == frozenset()
    assert not context.is_global_administrator
