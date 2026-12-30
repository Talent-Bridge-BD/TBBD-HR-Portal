"""Authenticated Streamable HTTP MCP server for TBBD workplace search."""

import contextlib
import logging
import os
from urllib.parse import parse_qs, urlsplit

import requests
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
INTERNAL_SEARCH_ROLES = frozenset({"Administrator", "HR Manager"})
ALL_ASSISTANT_ROLES = frozenset({
    "Administrator",
    "HR Manager",
    "Employee",
    "Employer Manager",
    "Employer",
    "Candidate",
})
ACCESS_TOOL_NAME = "Get_My_Access"
TOOL_ROLE_PERMISSIONS = {
    TOOL_NAME: INTERNAL_SEARCH_ROLES,
    ACCESS_TOOL_NAME: ALL_ASSISTANT_ROLES,
}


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
        "https://portal.talentbridgebd.com",
    )
    return [
        value.strip()
        for value in configured.split(",")
        if value.strip()
    ]


def _has_required_scope(principal):
    if not isinstance(principal, dict):
        return False

    claims = principal.get("claims")
    if not isinstance(claims, list):
        return False

    for claim in claims:
        if not isinstance(claim, dict):
            continue
        if str(claim.get("typ") or "").casefold() != "scp":
            continue

        value = claim.get("val")
        if isinstance(value, str) and "access_as_user" in value.split():
            return True

    return False


def _authorization_context(principal):
    if not principal or not _has_required_scope(principal):
        return None

    # Import lazily to avoid a circular import with main.py.
    import main

    try:
        return main.get_mcp_authorization_context(principal)
    except Exception:
        logger.exception("MCP authorization context resolution failed.")
        return None


def _has_tool_permission(context, tool_name):
    if context is None:
        return False

    permitted_roles = TOOL_ROLE_PERMISSIONS.get(tool_name, frozenset())
    import main

    return main.has_any_role(context, permitted_roles)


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

        if _authorization_context(principal) is None:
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


def _request_authorization_context(ctx):
    request = getattr(ctx, "request", None)
    if request is None:
        return None

    principal = getattr(request.state, "mcp_principal", None)
    return _authorization_context(principal)


async def _list_tools(ctx, params):
    authorization_context = _request_authorization_context(ctx)
    if authorization_context is None:
        return types.ListToolsResult(tools=[])

    available_tools = []
    if _has_tool_permission(authorization_context, ACCESS_TOOL_NAME):
        available_tools.append(
            types.Tool(
                name=ACCESS_TOOL_NAME,
                description=(
                    "Return the authenticated user's currently resolved "
                    "TBBD Workplace Assistant role categories. Does not expose "
                    "other users' or organization members' information."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {},
                },
            )
        )

    if _has_tool_permission(authorization_context, TOOL_NAME):
        available_tools.insert(
            0,
            types.Tool(
                name=TOOL_NAME,
                description=(
                    "Search TBBD internal HR policy documents in Azure AI Search "
                    "and return an answer based only on retrieved workplace "
                    "policy excerpts. Restricted to Administrators and HR Managers "
                    "until document-level audience filtering is available."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "maxLength": MAX_QUERY_LENGTH,
                            "description": "The internal HR policy question.",
                        }
                    },
                    "required": ["query"],
                },
            ),
        )

    return types.ListToolsResult(tools=available_tools)


async def _call_tool(ctx, params):
    authorization_context = _request_authorization_context(ctx)
    if authorization_context is None:
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="This identity is not authorized.")],
        )

    if params.name not in TOOL_ROLE_PERMISSIONS:
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Unknown tool.")],
        )

    if not _has_tool_permission(authorization_context, params.name):
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="This identity is not authorized for this tool.")],
        )

    if params.name == ACCESS_TOOL_NAME:
        roles = sorted(
            authorization_context.roles.intersection(ALL_ASSISTANT_ROLES)
        )
        return types.CallToolResult(
            content=[
                types.TextContent(
                    text="Your TBBD Workplace Assistant access is active."
                )
            ],
            structuredContent={
                "access": "active",
                "roles": roles,
            },
        )

    arguments = params.arguments or {}
    if not isinstance(arguments, dict):
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Invalid tool arguments.")],
        )

    raw_query = arguments.get("query")
    if not isinstance(raw_query, str) or not raw_query.strip():
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Query is required.")],
        )

    query = raw_query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        return types.CallToolResult(
            isError=True,
            content=[types.TextContent(text="Query is too long.")],
        )

    # Internal HR search remains limited to roles whose existing access is
    # established. External and employee search awaits document-level ACLs.
    import main

    try:
        results = main.search_hr_documents(query)
        answer = main.generate_workplace_answer(query, results)

        return types.CallToolResult(
            content=[types.TextContent(text=answer)],
            structuredContent={
                "answer": answer,
                "sources": [
                    {"document": result["document"]}
                    for result in results
                    if (
                        isinstance(result, dict)
                        and isinstance(result.get("document"), str)
                        and result["document"].strip()
                    )
                ],
            },
        )

    except requests.HTTPError:
        logger.exception("MCP Azure AI Search request failed.")
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(
                    text="The workplace knowledge search is temporarily unavailable."
                )
            ],
        )

    except Exception:
        logger.exception("MCP workplace search failed.")
        return types.CallToolResult(
            isError=True,
            content=[
                types.TextContent(
                    text="The workplace assistant could not process this request."
                )
            ],
        )


RESOURCE_URI = "tbbd://workplace/policies/search"


async def _list_resources(ctx, params):
    authorization_context = _request_authorization_context(ctx)
    if not _has_tool_permission(authorization_context, TOOL_NAME):
        return types.ListResourcesResult(resources=[])

    return types.ListResourcesResult(
        resources=[
            types.Resource(
                name="TBBD Workplace Policy Search",
                title="TBBD Workplace Policy Search",
                uri=RESOURCE_URI,
                description=(
                    "Search internal TBBD HR policy excerpts. "
                    "Append a URL-encoded q parameter containing "
                    "the policy question when reading this resource."
                ),
                mime_type="text/markdown",
            )
        ]
    )


async def _list_resource_templates(ctx, params):
    authorization_context = _request_authorization_context(ctx)
    if not _has_tool_permission(authorization_context, TOOL_NAME):
        return types.ListResourceTemplatesResult(resourceTemplates=[])

    return types.ListResourceTemplatesResult(
        resourceTemplates=[
            types.ResourceTemplate(
                name="TBBD Workplace Policy Search",
                title="TBBD Workplace Policy Search",
                uri_template="tbbd://workplace/policies/search{?q}",
                description=(
                    "Search internal TBBD HR policy excerpts. "
                    "Supply one q parameter containing the policy question."
                ),
                mime_type="text/markdown",
            )
        ]
    )


async def _read_resource(ctx, params):
    authorization_context = _request_authorization_context(ctx)
    if not _has_tool_permission(authorization_context, TOOL_NAME):
        raise ValueError("This identity is not authorized.")

    uri = getattr(params, "uri", None)
    if not isinstance(uri, str) or not uri:
        raise ValueError("A valid workplace resource URI is required.")

    try:
        parsed = urlsplit(uri)
    except ValueError:
        raise ValueError("Unknown workplace resource.") from None

    if (
        parsed.scheme != "tbbd"
        or parsed.netloc != "workplace"
        or parsed.path != "/policies/search"
        or parsed.fragment
    ):
        raise ValueError("Unknown workplace resource.")

    if not parsed.query:
        guide = (
            "# TBBD Workplace Policy Search\n\n"
            "This resource provides access to internal workplace policy search.\n\n"
            "Use the resource template "
            "`tbbd://workplace/policies/search{?q}` and supply "
            "one URL-encoded `q` parameter containing your policy question.\n\n"
            "Example: `tbbd://workplace/policies/search?q=Annual%20leave`"
        )
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=uri,
                    mime_type="text/markdown",
                    text=guide,
                )
            ]
        )

    try:
        query_params = parse_qs(
            parsed.query,
            keep_blank_values=True,
            strict_parsing=True,
        )
    except ValueError:
        raise ValueError("Invalid resource query parameters.") from None

    if set(query_params) != {"q"} or len(query_params["q"]) != 1:
        raise ValueError("A single q query parameter is required.")

    query = query_params["q"][0].strip()
    if not query:
        raise ValueError("A policy search query is required.")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("The policy search query is too long.")

    import main

    try:
        results = main.search_hr_documents(query)
        sections = ["# TBBD Workplace Policy Search Results"]

        if not results:
            sections.append("No relevant policy excerpts were found.")

        for index, result in enumerate(results, start=1):
            if not isinstance(result, dict):
                continue

            document = result.get("document")
            snippet = result.get("snippet")

            if not isinstance(snippet, str) or not snippet.strip():
                continue

            if not isinstance(document, str) or not document.strip():
                document = "TBBD HR Policy"

            sections.append(
                f"## {index}. {document.strip()}\n\n{snippet.strip()}"
            )

        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=uri,
                    mime_type="text/markdown",
                    text="\n\n".join(sections),
                )
            ]
        )

    except requests.HTTPError:
        logger.exception("MCP resource Azure AI Search request failed.")
        raise ValueError(
            "The workplace knowledge search is temporarily unavailable."
        ) from None

    except ValueError:
        raise

    except Exception:
        logger.exception("MCP workplace resource read failed.")
        raise ValueError(
            "The workplace resource could not be read."
        ) from None


mcp_server = Server(
    "TBBD-HR-Portal",
    on_list_tools=_list_tools,
    on_call_tool=_call_tool,
    on_list_resources=_list_resources,
    on_list_resource_templates=_list_resource_templates,
    on_read_resource=_read_resource,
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
