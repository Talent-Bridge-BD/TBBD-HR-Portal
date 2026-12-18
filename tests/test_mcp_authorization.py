import pytest
from fastapi.testclient import TestClient

import main


client = TestClient(main.app)

ALLOWED_TENANT = main.TBBD_TENANT_ID

DENIED_ROLES = [
    "Candidate",
    "Employer",
    "Employer Manager",
    "Employee",
]


def make_principal(role=None, tenant_id=ALLOWED_TENANT):
    return {
        "tenant_id": tenant_id,
        "id": "test-user-id",
        "object_id": "test-user-id",
        "roles": [role] if role else [],
        "groups": [],
        "claims": {},
    }


def mcp_payload(method):
    if method == "tools/call":
        return {
            "jsonrpc": "2.0",
            "id": 7,
            "method": method,
            "params": {
                "name": "Semantic_Hybrid_Search",
                "arguments": {"query": "annual leave policy"},
            },
        }

    return {
        "jsonrpc": "2.0",
        "id": 7,
        "method": method,
    }


@pytest.mark.parametrize("method", ["tools/list", "tools/call"])
def test_mcp_requires_authentication(monkeypatch, method):
    monkeypatch.setattr(main, "get_request_principal", lambda request: None)

    response = client.post("/mcp", json=mcp_payload(method))

    assert response.status_code == 401


@pytest.mark.parametrize("method", ["tools/list", "tools/call"])
@pytest.mark.parametrize("role", DENIED_ROLES)
def test_mcp_denies_non_authorized_roles(monkeypatch, method, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    search_called = []
    monkeypatch.setattr(
        main,
        "search_hr_documents",
        lambda query: search_called.append(query) or [],
    )

    response = client.post("/mcp", json=mcp_payload(method))

    assert response.status_code == 403
    assert search_called == []


@pytest.mark.parametrize("method", ["tools/list", "tools/call"])
def test_mcp_denies_foreign_tenant(monkeypatch, method):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(
            "Administrator",
            tenant_id="00000000-0000-0000-0000-000000000000",
        ),
    )

    response = client.post("/mcp", json=mcp_payload(method))

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_authorized_role_can_list_tools(monkeypatch, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )

    response = client.post("/mcp", json=mcp_payload("tools/list"))

    assert response.status_code == 200
    assert response.json()["result"]["tools"][0]["name"] == (
        "Semantic_Hybrid_Search"
    )


@pytest.mark.parametrize("role", ["Administrator", "HR Manager"])
def test_authorized_role_can_call_search(monkeypatch, role):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal(role),
    )
    monkeypatch.setattr(
        main,
        "search_hr_documents",
        lambda query: [{"snippet": "Approved leave policy"}],
    )
    monkeypatch.setattr(
        main,
        "generate_workplace_answer",
        lambda query, results: "Leave policy answer",
    )

    response = client.post("/mcp", json=mcp_payload("tools/call"))

    assert response.status_code == 200
    assert response.json()["result"]["answer"] == "Leave policy answer"
    assert response.json()["result"]["content"] == [
        {"snippet": "Approved leave policy"}
    ]


def test_mcp_hides_unexpected_search_errors(monkeypatch):
    monkeypatch.setattr(
        main,
        "get_request_principal",
        lambda request: make_principal("HR Manager"),
    )

    def raise_search_error(query):
        raise RuntimeError("secret internal service detail")

    monkeypatch.setattr(main, "search_hr_documents", raise_search_error)

    response = client.post("/mcp", json=mcp_payload("tools/call"))

    assert response.status_code == 200
    assert response.json()["error"] == (
        "The workplace assistant could not process this request."
    )
    assert "secret internal service detail" not in response.text
