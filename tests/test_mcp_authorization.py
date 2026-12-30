import json

import pytest
from fastapi.testclient import TestClient

import main
import services.local_auth as local_auth


ALLOWED_TENANT = main.TBBD_TENANT_ID
from mcp_types.version import LATEST_HANDSHAKE_VERSION
PROTOCOL_VERSION = LATEST_HANDSHAKE_VERSION
TOOL_NAME = "Semantic_Hybrid_Search"
ACCESS_TOOL_NAME = "Get_My_Access"


def make_principal(
    role=None,
    tenant_id=ALLOWED_TENANT,
    groups=None,
    scopes="access_as_user",
):
    return {
        "id": "test-user-001",
        "object_id": "test-object-001",
        "tenant_id": tenant_id,
        "roles": [role] if role else [],
        "groups": list(groups or []),
        "claims": (
            [{"typ": "scp", "val": scopes}]
            if isinstance(scopes, str) and scopes
            else []
        ),
    }


@pytest.fixture(autouse=True)
def stub_mcp_authorization_context(monkeypatch):
    """Keep transport tests independent from Azure SQL and identity providers."""
    real_resolver = main.get_mcp_authorization_context

    def resolve(principal):
        if not isinstance(principal, dict):
            return None

        tenant_id = str(principal.get("tenant_id") or "")
        is_employer = main.is_employer_external_principal(principal)
        is_candidate = (
            principal.get("identity_provider") == "candidate_external_id"
            and tenant_id.casefold() == main.TBBD_EXTERNAL_ID_TENANT_ID.casefold()
        )
        if (
            tenant_id.casefold() != main.TBBD_TENANT_ID.casefold()
            and not is_employer
            and not is_candidate
        ):
            return None

        normalized = dict(principal)
        if is_employer:
            normalized["roles"] = [
                role for role in normalized.get("roles", [])
                if role in {"Employer Manager", "Employer"}
            ]
            normalized["claims"] = [
                claim for claim in normalized.get("claims", [])
                if not (
                    isinstance(claim, dict)
                    and claim.get("typ") in {"role", "roles"}
                    and claim.get("val") not in {"Employer Manager", "Employer"}
                )
            ]
        elif is_candidate:
            normalized["roles"] = []
            normalized["claims"] = [
                claim for claim in normalized.get("claims", [])
                if not (
                    isinstance(claim, dict)
                    and claim.get("typ") in {"role", "roles"}
                )
            ]
            if normalized.get("test_candidate_active"):
                normalized["roles"] = ["Candidate"]
        context = main.build_authorization_context_from_principal(
            normalized,
            memberships=(),
        )
        roles = set(context.roles)
        if (
            not roles
            and tenant_id.casefold() == main.TBBD_TENANT_ID.casefold()
            and not is_employer
            and not is_candidate
        ):
            roles.add("Employee")
        resolved = main.build_authorization_context(
            user_id=str(normalized.get("id") or ""),
            roles=roles,
            memberships=(),
        )
        return resolved if resolved.roles else None

    monkeypatch.setattr(main, "get_mcp_authorization_context", resolve)
    return real_resolver


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app, base_url="https://portal.talentbridgebd.com") as test_client:
        yield test_client


def parse_sse(response):
    payloads = [
        line[6:]
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert payloads, f"No SSE data received: {response.text}"
    return json.loads(payloads[-1])


def initialize_session(client):
    response = client.post(
        "/mcp/",
        headers={
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {
                    "name": "TBBD-MCP-Authorization-Tests",
                    "version": "1.0.0",
                },
            },
        },
    )

    assert response.status_code == 200, response.text

    payload = parse_sse(response)
    negotiated_version = payload["result"]["protocolVersion"]

    session_id = response.headers.get("mcp-session-id")
    assert session_id, "MCP initialization did not return a session ID."

    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": negotiated_version,
        "Mcp-Session-Id": session_id,
    }

    notification = client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        },
    )
    assert notification.status_code == 202, notification.text

    return headers
def mcp_request(client, principal, method, params=None):
    # Authentication is checked on every HTTP request.
    headers = initialize_session(client)

    response = client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": method,
            "params": params or {},
        },
    )

    return response, parse_sse(response) if response.status_code == 200 else None


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
def test_mcp_endpoint_paths_do_not_redirect(client, monkeypatch, path):
    monkeypatch.setattr(main, "get_request_principal", lambda request: None)

    response = client.post(
        path,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        follow_redirects=False,
    )

    assert response.status_code == 401
    assert "location" not in response.headers

@pytest.mark.parametrize("method", ["tools/list", "tools/call"])
def test_mcp_rejects_unauthenticated_requests(client, monkeypatch, method):
    monkeypatch.setattr(main, "get_request_principal", lambda request: None)

    response = client.post("/mcp/", json={"method": method})

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    ["Candidate", "Employer", "Employer Manager", "Employee"],
)
def test_non_hr_roles_can_list_only_their_access_tool(client, monkeypatch, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(client, None, "tools/list")

    assert response.status_code == 200
    names = [tool["name"] for tool in payload["result"]["tools"]]
    assert names == [ACCESS_TOOL_NAME]
    assert TOOL_NAME not in names


@pytest.mark.parametrize(
    "role",
    ["Administrator", "HR Manager", "Employee", "Employer Manager", "Employer", "Candidate"],
)
def test_access_tool_reports_only_the_authenticated_user_roles(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(
        client,
        None,
        "tools/call",
        {"name": ACCESS_TOOL_NAME, "arguments": {}},
    )

    assert response.status_code == 200
    result = payload["result"]["structuredContent"]
    assert result["access"] == "active"
    assert result["roles"] == [role]




def test_mcp_rejects_foreign_tenant(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(
            "Administrator",
            tenant_id="00000000-0000-0000-0000-000000000001",
        ),
    )

    response = client.post("/mcp/", json={"method": "tools/list"})

    assert response.status_code == 403


@pytest.mark.parametrize(
    "scopes",
    [None, "", "openid profile", "access_as_user_extra"],
)
def test_mcp_rejects_missing_or_incorrect_delegated_scope(
    client,
    monkeypatch,
    scopes,
):
    principal = make_principal("Administrator", scopes=scopes)
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: principal,
    )

    response = client.post("/mcp/", json={"method": "tools/list"})
    assert response.status_code == 403


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_mcp_authorized_roles_can_list_tools(client, monkeypatch, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(client, None, "tools/list")

    assert response.status_code == 200
    assert payload["id"] == 2
    assert payload["result"]["tools"][0]["name"] == TOOL_NAME


def test_mcp_session_rejects_identity_change_before_tool_call(
    client,
    monkeypatch,
):
    current_principal = [make_principal("Administrator")]
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: current_principal[0],
    )

    search_called = False

    def unexpected_search(query):
        nonlocal search_called
        search_called = True
        raise AssertionError(
            "Search must not execute for an unauthorized identity."
        )

    monkeypatch.setattr(main, "search_hr_documents", unexpected_search)

    # Initialize the session as an authorized Administrator.
    headers = initialize_session(client)

    # Attempt to reuse the same session as an Employee.
    current_principal[0] = make_principal("Employee")

    response = client.post(
        "/mcp/",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": TOOL_NAME,
                "arguments": {"query": "Annual leave policy"},
            },
        },
    )

    assert response.status_code == 200
    assert search_called is False
    payload = parse_sse(response)
    assert payload["result"]["isError"] is True
    assert "not authorized for this tool" in (
        payload["result"]["content"][0]["text"]
    )


@pytest.mark.parametrize(
    "group_id",
    [
        "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
        "9a977cf0-7c9f-4024-9415-357a8a4292bc",
    ],
)
def test_mcp_authorized_security_groups_can_list_tools(
    client,
    monkeypatch,
    group_id,
):
    principal = make_principal(groups=[group_id])
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: principal,
    )

    response, payload = mcp_request(client, principal, "tools/list")

    assert response.status_code == 200
    assert payload["result"]["tools"][0]["name"] == TOOL_NAME


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_mcp_authorized_roles_can_call_search(client, monkeypatch, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )
    monkeypatch.setattr(
        main,
        "search_hr_documents",
        lambda query: [
            {
                "document": "Leave Policy.pdf",
                "source": "https://sharepoint.internal/sites/hr/LeavePolicy.pdf",
                "score": 0.99,
                "snippet": "Internal retrieved policy excerpt.",
            }
        ],
    )
    monkeypatch.setattr(
        main,
        "generate_workplace_answer",
        lambda query, results: "The approved leave policy answer.",
    )

    response, payload = mcp_request(
        client,
        None,
        "tools/call",
        {
            "name": TOOL_NAME,
            "arguments": {"query": "Annual leave policy"},
        },
    )

    assert response.status_code == 200
    result = payload["result"]
    assert result["structuredContent"]["answer"] == (
        "The approved leave policy answer."
    )
    assert result["structuredContent"]["sources"] == [
        {"document": "Leave Policy.pdf"}
    ]
    assert "sharepoint.internal" not in response.text
    assert "Internal retrieved policy excerpt." not in response.text
    assert result["content"][0]["text"] == (
        "The approved leave policy answer."
    )


def test_mcp_rejects_non_string_query(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("HR Manager"),
    )

    response, payload = mcp_request(
        client,
        None,
        "tools/call",
        {
            "name": TOOL_NAME,
            "arguments": {"query": ["not", "a", "string"]},
        },
    )

    assert response.status_code == 200
    assert payload["result"]["isError"] is True
    assert "Query is required." in payload["result"]["content"][0]["text"]


def test_mcp_rejects_query_exceeding_maximum_length(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("HR Manager"),
    )

    def unexpected_search(query):
        pytest.fail("Search must not execute for an oversized query.")

    monkeypatch.setattr(main, "search_hr_documents", unexpected_search)

    response, payload = mcp_request(
        client,
        None,
        "tools/call",
        {
            "name": TOOL_NAME,
            "arguments": {"query": "x" * 2001},
        },
    )

    assert response.status_code == 200
    assert payload["result"]["isError"] is True
    assert "Query is too long." in payload["result"]["content"][0]["text"]


def test_mcp_hides_internal_search_exception(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("HR Manager"),
    )

    def failing_search(query):
        raise RuntimeError("secret internal service detail")

    monkeypatch.setattr(main, "search_hr_documents", failing_search)

    response, payload = mcp_request(
        client,
        None,
        "tools/call",
        {
            "name": TOOL_NAME,
            "arguments": {"query": "Annual leave"},
        },
    )

    assert response.status_code == 200
    result = payload["result"]
    assert result["isError"] is True
    assert (
        "The workplace assistant could not process this request."
        in result["content"][0]["text"]
    )
    assert "secret internal service detail" not in response.text


def test_mcp_rejects_unknown_method(client, monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("Administrator"),
    )

    response, payload = mcp_request(
        client,
        None,
        "unknown/method",
    )

    assert response.status_code == 200
    assert payload["error"]["code"] == -32601


def test_mcp_rejects_configured_employer_external_identity(
    client,
    monkeypatch,
):
    principal = make_principal(
        "HR Manager",
        tenant_id=main.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    )
    principal["object_id"] = "employer-object-001"
    principal["audiences"] = [
        local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
    ]

    assert main.is_employer_external_principal(principal)

    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: principal,
    )

    def unexpected_search(query):
        pytest.fail(
            "Search must not run for an employer external identity."
        )

    monkeypatch.setattr(
        main,
        "search_hr_documents",
        unexpected_search,
    )

    response = client.post("/mcp/", json={"method": "tools/list"})

    assert response.status_code == 403


def _stub_mcp_repositories(
    monkeypatch,
    *,
    memberships=(),
    candidate_status=None,
    profile=None,
    application_user_id=None,
):
    monkeypatch.setattr(
        main,
        "_resolve_application_user_id",
        lambda principal: application_user_id or principal["id"],
    )
    monkeypatch.setattr(
        main._organization_repository,
        "get_active_memberships",
        lambda user_id: list(memberships),
    )
    monkeypatch.setattr(
        main._user_profile_repository,
        "get_by_email",
        lambda email: profile,
    )
    monkeypatch.setattr(
        main._application_role_assignment_repository,
        "assignment_status",
        lambda principal_id, role: candidate_status,
    )


def test_mcp_context_resolves_workforce_employee_fallback(
    monkeypatch,
    stub_mcp_authorization_context,
):
    _stub_mcp_repositories(monkeypatch)

    context = stub_mcp_authorization_context(
        make_principal(role=None)
    )

    assert context is not None
    assert context.roles == frozenset({"Employee"})


def test_mcp_context_requires_active_candidate_assignment(
    monkeypatch,
    stub_mcp_authorization_context,
):
    principal = make_principal(
        "Candidate",
        tenant_id=main.TBBD_EXTERNAL_ID_TENANT_ID,
    )
    principal["identity_provider"] = "candidate_external_id"
    _stub_mcp_repositories(monkeypatch, candidate_status="active")

    context = stub_mcp_authorization_context(principal)

    assert context is not None
    assert context.roles == frozenset({"Candidate"})


def test_mcp_context_does_not_trust_external_employer_role_claims(
    monkeypatch,
    stub_mcp_authorization_context,
):
    principal = make_principal(
        "Administrator",
        tenant_id=main.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    )
    principal["object_id"] = "employer-object-001"
    principal["audiences"] = [
        local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
    ]
    _stub_mcp_repositories(monkeypatch, memberships=())

    context = stub_mcp_authorization_context(principal)

    assert context is None


def test_mcp_context_resolves_employer_role_from_active_membership(
    monkeypatch,
    stub_mcp_authorization_context,
):
    from types import SimpleNamespace

    principal = make_principal(
        "Administrator",
        tenant_id=main.TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    )
    principal["object_id"] = "employer-object-001"
    principal["audiences"] = [
        local_auth.TBBD_EMPLOYER_EXTERNAL_ID_CLIENT_ID,
    ]
    membership = SimpleNamespace(
        user_id="application-user-001",
        organization_id="organization-001",
        role="Employer Manager",
        status="active",
    )
    _stub_mcp_repositories(
        monkeypatch,
        memberships=[membership],
        application_user_id="application-user-001",
    )

    context = stub_mcp_authorization_context(principal)

    assert context is not None
    assert context.roles == frozenset({"Employer Manager"})
    assert context.organization_ids == frozenset({"organization-001"})


def test_mcp_context_does_not_trust_unassigned_workforce_candidate_role(
    monkeypatch,
    stub_mcp_authorization_context,
):
    _stub_mcp_repositories(monkeypatch, candidate_status="inactive")

    context = stub_mcp_authorization_context(
        make_principal("Candidate")
    )

    assert context is not None
    assert context.roles == frozenset({"Employee"})


def test_mcp_context_grants_workforce_candidate_only_when_assignment_active(
    monkeypatch,
    stub_mcp_authorization_context,
):
    _stub_mcp_repositories(monkeypatch, candidate_status="active")

    context = stub_mcp_authorization_context(
        make_principal("Candidate")
    )

    assert context is not None
    assert context.roles == frozenset({"Candidate"})

@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_mcp_resources_are_listed_only_for_hr_roles(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(client, None, "resources/list")

    assert response.status_code == 200
    resources = payload["result"]["resources"]
    assert len(resources) == 1
    assert resources[0]["uri"] == "tbbd://workplace/policies/search"
    assert resources[0]["mimeType"] == "text/markdown"


@pytest.mark.parametrize(
    "role",
    ["Candidate", "Employer", "Employer Manager", "Employee"],
)
def test_non_hr_roles_cannot_discover_internal_policy_resources(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(client, None, "resources/list")

    assert response.status_code == 200
    assert payload["result"]["resources"] == []


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_hr_roles_can_list_policy_resource_templates(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(
        client,
        None,
        "resources/templates/list",
    )

    assert response.status_code == 200
    templates = payload["result"]["resourceTemplates"]
    assert len(templates) == 1
    assert (
        templates[0]["uriTemplate"]
        == "tbbd://workplace/policies/search{?q}"
    )


@pytest.mark.parametrize(
    "role",
    ["Candidate", "Employer", "Employer Manager", "Employee"],
)
def test_non_hr_roles_cannot_discover_internal_policy_templates(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response, payload = mcp_request(
        client,
        None,
        "resources/templates/list",
    )

    assert response.status_code == 200
    assert payload["result"]["resourceTemplates"] == []


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_hr_roles_can_read_policy_resource(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    search_called = []

    def fake_search(query):
        search_called.append(query)
        return [
            {
                "document": "Annual Leave Policy",
                "snippet": "Employees may apply for annual leave.",
                "source": "internal-test-source",
                "score": 0.95,
            }
        ]

    monkeypatch.setattr(main, "search_hr_documents", fake_search)

    response, payload = mcp_request(
        client,
        None,
        "resources/read",
        {
            "uri": (
                "tbbd://workplace/policies/search"
                "?q=Annual%20leave"
            )
        },
    )

    assert response.status_code == 200
    assert search_called == ["Annual leave"]

    contents = payload["result"]["contents"]
    assert len(contents) == 1
    assert contents[0]["mimeType"] == "text/markdown"
    assert "Annual Leave Policy" in contents[0]["text"]
    assert "Employees may apply for annual leave." in contents[0]["text"]
    assert "internal-test-source" not in contents[0]["text"]


@pytest.mark.parametrize(
    "role",
    ["Candidate", "Employer", "Employer Manager", "Employee"],
)
def test_non_hr_roles_cannot_read_internal_policy_resource(
    client,
    monkeypatch,
    role,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    search_called = []

    def fake_search(query):
        search_called.append(query)
        return []

    monkeypatch.setattr(main, "search_hr_documents", fake_search)

    response, payload = mcp_request(
        client,
        None,
        "resources/read",
        {
            "uri": (
                "tbbd://workplace/policies/search?q=Annual%20leave"
            )
        },
    )

    assert response.status_code == 200
    assert payload.get("error") or payload.get("result", {}).get("isError")
    assert search_called == []


@pytest.mark.parametrize(
    "uri",
    [
        "https://workplace/policies/search?q=leave",
        "tbbd://other/policies/search?q=leave",
        "tbbd://workplace/other?q=leave",
        "tbbd://workplace/policies/search?q=leave#fragment",
    ],
)
def test_policy_resource_rejects_invalid_uris(
    client,
    monkeypatch,
    uri,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("Administrator"),
    )

    search_called = []

    def fake_search(query):
        search_called.append(query)
        return []

    monkeypatch.setattr(main, "search_hr_documents", fake_search)

    response, payload = mcp_request(
        client,
        None,
        "resources/read",
        {"uri": uri},
    )

    assert response.status_code == 200
    assert payload.get("error") or payload.get("result", {}).get("isError")
    assert search_called == []


@pytest.mark.parametrize(
    "query",
    [
        "q=leave&q=holiday",
        "q=",
        "q=leave&other=value",
        "q=leave&",
        "q=" + ("x" * 2001),
    ],
)
def test_policy_resource_rejects_invalid_queries_without_search(
    client,
    monkeypatch,
    query,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("HR Manager"),
    )

    search_called = []

    def fake_search(value):
        search_called.append(value)
        return []

    monkeypatch.setattr(main, "search_hr_documents", fake_search)

    response, payload = mcp_request(
        client,
        None,
        "resources/read",
        {
            "uri": f"tbbd://workplace/policies/search?{query}"
        },
    )

    assert response.status_code == 200
    assert payload.get("error") or payload.get("result", {}).get("isError")
    assert search_called == []


def test_policy_resource_without_query_returns_usage_guide(
    client,
    monkeypatch,
):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("Administrator"),
    )

    search_called = []

    def fake_search(query):
        search_called.append(query)
        return []

    monkeypatch.setattr(main, "search_hr_documents", fake_search)

    response, payload = mcp_request(
        client,
        None,
        "resources/read",
        {"uri": "tbbd://workplace/policies/search"},
    )

    assert response.status_code == 200
    contents = payload["result"]["contents"]
    assert len(contents) == 1
    assert "TBBD Workplace Policy Search" in contents[0]["text"]
    assert "URL-encoded" in contents[0]["text"]
    assert search_called == []
