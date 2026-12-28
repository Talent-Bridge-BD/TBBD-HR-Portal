import json

import pytest
from fastapi.testclient import TestClient

import main
import services.local_auth as local_auth


ALLOWED_TENANT = main.TBBD_TENANT_ID
from mcp_types.version import LATEST_HANDSHAKE_VERSION
PROTOCOL_VERSION = LATEST_HANDSHAKE_VERSION
TOOL_NAME = "Semantic_Hybrid_Search"


def make_principal(
    role=None,
    tenant_id=ALLOWED_TENANT,
    groups=None,
    scope="access_as_user",
):
    claims = (
        [{"typ": "scp", "val": scope}]
        if isinstance(scope, str)
        else []
    )
    return {
        "id": "test-user-001",
        "object_id": "test-object-001",
        "tenant_id": tenant_id,
        "roles": [role] if role else [],
        "groups": list(groups or []),
        "claims": claims,
    }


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


def test_mcp_trailing_slash_route_does_not_redirect(client, monkeypatch):
    monkeypatch.setattr(main, "get_request_principal", lambda request: None)

    response = client.post(
        "/mcp/",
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


@pytest.mark.parametrize("method", ["tools/list", "tools/call"])
@pytest.mark.parametrize(
    "role",
    ["Candidate", "Employer", "Employer Manager", "Employee"],
)
def test_mcp_rejects_unauthorized_roles(client, monkeypatch, method, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response = client.post("/mcp/", json={"method": method})

    assert response.status_code == 403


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
    "scope",
    [None, "", "openid profile", "access_as_user_extra"],
)
def test_mcp_rejects_missing_or_incorrect_scope(client, monkeypatch, scope):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("Administrator", scope=scope),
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

    assert response.status_code == 403
    assert search_called is False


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
                "source": "https://loyaltrademanagementltd315.sharepoint.com/sites/tbbd-hr-documents/Shared%20Documents/LeavePolicy.pdf",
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
        {
            "document": "Leave Policy.pdf",
            "url": (
                "https://loyaltrademanagementltd315.sharepoint.com"
                "/sites/tbbd-hr-documents/Shared%20Documents/LeavePolicy.pdf"
            ),
        }
    ]
    assert "sharepoint.internal" not in response.text
    assert "Internal retrieved policy excerpt." not in response.text
    assert result["content"][0]["text"] == (
        "The approved leave policy answer."
    )


@pytest.mark.parametrize(
    ("source_url", "expected"),
    [
        (
            "https://loyaltrademanagementltd315.sharepoint.com/sites/tbbd-hr-documents/Shared%20Documents/LeavePolicy.pdf",
            True,
        ),
        ("http://loyaltrademanagementltd315.sharepoint.com/sites/tbbd-hr-documents/file.pdf", False),
        ("https://example.com/sites/tbbd-hr-documents/file.pdf", False),
        ("https://loyaltrademanagementltd315.sharepoint.com/sites/other-site/file.pdf", False),
        ("https://user@loyaltrademanagementltd315.sharepoint.com/sites/tbbd-hr-documents/file.pdf", False),
        ("https://loyaltrademanagementltd315.sharepoint.com:8443/sites/tbbd-hr-documents/file.pdf", False),
    ],
)
def test_mcp_source_url_allowlist(source_url, expected):
    from services.mcp_server import _safe_source_url

    result = _safe_source_url(source_url)
    assert (result == source_url) is expected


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
