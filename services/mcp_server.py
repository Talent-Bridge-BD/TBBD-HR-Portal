"""Authenticated Streamable HTTP MCP server for TBBD workplace search."""

import contextlib
import logging
import os

import requests
from urllib.parse import urlsplit
from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp import types
from mcp.server import Server
from mcp.server.streamable_http_manager import (
    StreamableHTTPASGIApp,
    StreamableHTTPSessionManager,
)
from mcp.server.transport_security import TransportSecuritySettings

logger = logging.getLogger(__name__)

TOOL_NAME = "Semantic_Hybrid_Search"
MAX_QUERY_LENGTH = 2000
ALLOWED_ROLES = {"Administrator", "HR Manager"}


def _safe_source_url(value):
    """Return only approved TBBD HR SharePoint document URLs."""
    if not isinstance(value, str) or not value.strip():
        return None

    candidate = value.strip()

    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        return None

    if (
        parsed.scheme.lower() != "https"
        or parsed.hostname != "loyaltrademanagementltd315.sharepoint.com"
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or not parsed.path.startswith("/sites/tbbd-hr-documents/")
    ):
        return None

    return candidate


def _source_metadata(result):
    document = result.get("document")

    if not isinstance(document, str) or not document.strip():
        return None

    metadata = {"document": document.strip()}
    source_url = _safe_source_url(result.get("source"))

    if source_url:
        metadata["url"] = source_url

    return metadata


def _allowed_hosts():
    configured = os.getenv(
        "MCP_ALLOWED_HOSTS",
        "portal.talentbridgebd.com",
    )
    hosts = {
        value.strip()
        for value in configured.split(",")
        if value.strip()
    }

    app_service_hostname = os.getenv("WEBSITE_HOSTNAME")
    if app_service_hostname:
        hosts.add(app_service_hostname.strip())

    return sorted(hosts)


def _allowed_origins():
    configured = os.getenv(
        "MCP_ALLOWED_ORIGINS",
        'https://portal.talentbridgebd.com',
    )
    return [
        value.strip()
        for value in configured.split(",")
        if value.strip()
    ]


def _has_required_scope(principal):
    if not isinstance(principal, dict):
        return False

    claims = principal.get("claims") or []
    if not isinstance(claims, list):
        return False

    scopes = set()
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        if str(claim.get("typ") or "").casefold() != "scp":
            continue
        value = claim.get("val")
        if isinstance(value, str):
            scopes.update(value.split())

    return "access_as_user" in scopes


def _authorized_principal(principal):
    if not principal or not _has_required_scope(principal):
        return False

    # Import lazily to avoid a circular import with main.py.
    import main

    tenant_id = str(principal.get("tenant_id") or "")
    if tenant_id.casefold() != main.TBBD_TENANT_ID.casefold():
        return False

    if main.is_employer_external_principal(principal):
        return False

    authorization_context = main.build_authorization_context_from_principal(
        principal,
        memberships=(),
    )

    return main.has_any_role(authorization_context, ALLOWED_ROLES)


class MCPAuthenticationASGI:
    """Authenticate and authorize every HTTP request to the MCP transport."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        import main

        request = Request(scope, receive)

        try:
            principal = main.get_request_principal(request)
        except HTTPException as exc:
            response = JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
            )
            await response(scope, receive, send)
            return
        except Exception:
            logger.exception("MCP authentication failed.")
            response = JSONResponse(
                {"detail": "Authentication is required."},
                status_code=401,
            )
            await response(scope, receive, send)
            return

        if not principal:
            response = JSONResponse(
                {"detail": "Authentication is required."},
                status_code=401,
            )
            await response(scope, receive, send)
            return

        if not _authorized_principal(principal):
            response = JSONResponse(
                {
                    "detail": (
                        "This identity is not authorized to use "
                        "the workplace search."
                    )
                },
                status_code=403,
            )
            await response(scope, receive, send)
            return

        scope.setdefault("state", {})["mcp_principal"] = principal
        await self.app(scope, receive, send)


def _request_is_authorized(ctx):
    request = getattr(ctx, "request", None)
    if request is None:
        return False

    principal = getattr(request.state, "mcp_principal", None)
    return _authorized_principal(principal)


async def _list_tools(ctx, params):
    if not _request_is_authorized(ctx):
        return types.ListToolsResult(tools=[])

    return types.ListToolsResult(
        tools=[
        types.Tool(
            name=TOOL_NAME,
            description=(
                "Search TBBD HR policy documents in Azure AI Search "
                "and return an answer based only on retrieved "
                "workplace policy excerpts."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "maxLength": MAX_QUERY_LENGTH,
                        "description": (
                            "The employee's HR-related question."
                        ),
                    }
                },
                "required": ["query"],
            },
        )
        ]
    )


async def _call_tool(ctx, params):
    if not _request_is_authorized(ctx):
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(text="This identity is not authorized.")
            ],
        )

    if params.name != TOOL_NAME:
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Unknown tool.")],
        )

    arguments = params.arguments or {}
    if not isinstance(arguments, dict):
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(text="Invalid tool arguments.")
            ],
        )

    raw_query = arguments.get("query")
    if not isinstance(raw_query, str) or not raw_query.strip():
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(text="Query is required.")
            ],
        )

    query = raw_query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Query is too long.")],
        )

    # Reuse the existing portal search and approved-answer functions.
    import main

    try:
        results = main.search_hr_documents(query)
        answer = main.generate_workplace_answer(query, results)

        return types.CallToolResult(
            content=[types.TextContent(text=answer)],
            structuredContent={
                "answer": answer,
                "sources": [
                    source
                    for result in results
                    if isinstance(result, dict)
                    for source in [_source_metadata(result)]
                    if source is not None
                ],
            },
        )

    except requests.HTTPError:
        logger.exception("MCP Azure AI Search request failed.")
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(
                    text=(
                        "The workplace knowledge search is "
                        "temporarily unavailable."
                    )
                )
            ],
        )

    except Exception:
        logger.exception("MCP workplace search failed.")
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(
                    text=(
                        "The workplace assistant could not "
                        "process this request."
                    )
                )
            ],
        )


mcp_server = Server(
    "TBBD-HR-Portal",
    on_list_tools=_list_tools,
    on_call_tool=_call_tool,
)

transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=_allowed_hosts(),
    allowed_origins=_allowed_origins(),
)

session_manager = StreamableHTTPSessionManager(
    app=mcp_server,
    json_response=False,
    stateless=False,
    security_settings=transport_security,
)

_transport_app = StreamableHTTPASGIApp(session_manager)
asgi_app = MCPAuthenticationASGI(_transport_app)


@contextlib.asynccontextmanager
async def lifespan(app):
    async with session_manager.run():
        yield
