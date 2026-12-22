from api.administrator import router as administrator_router
from api.administrator_activity import router as administrator_activity_router
from api.activity import router as activity_router
from api.administrator_organizations import router as administrator_organizations_router
from api.administrator_candidate_approvals import router as administrator_candidate_approvals_router
from api.administrator_candidate_roles import router as administrator_candidate_roles_router
from api.employer_access_requests import (
    router as employer_access_requests_router,
    public_router as public_employer_access_requests_router,
)

import os
import logging
from fastapi import FastAPI
...
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException, Request
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from services.authorization import (
    build_authorization_context,
    build_authorization_context_from_principal,
    has_any_role,
    is_global_administrator,
)
from services.local_auth import (
    TBBD_TENANT_ID,
    TBBD_EXTERNAL_ID_TENANT_ID,
    TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID,
    TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
    TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
    get_request_principal,
    is_employer_external_principal,
    has_external_employer_manager_group,
)
from repositories.external_identity import SqlExternalIdentityMappingRepository
from repositories.organization import SqlOrganizationRepository
from repositories.user_profile import SqlUserProfileRepository
from api import candidate as candidate_api
from api.candidate import router as candidate_router
from api.employer import router as employer_router
from api.job import router as job_router
from api.job_compensation import router as job_compensation_router
from api.job_request import router as job_request_router
from api.application import router as application_router
from api.interview import router as interview_router
from api.trade_test import router as trade_test_router
from api.screening import router as screening_router
from api.medical_examination import router as medical_examination_router
from api.visa_processing import router as visa_processing_router
from api.ticketing import router as ticketing_router
from api.onboarding import router as onboarding_router
from api.hiring import router as hiring_router
from api.user_profile import router as user_profile_router
from api.recruitment_pipeline import router as recruitment_pipeline_router
from api.organization import router as organization_router
from api.tasks import router as tasks_router
from api.notifications import router as notifications_router
from api.administrator_notifications import (
    router as administrator_notifications_router
)

app = FastAPI()
logger = logging.getLogger(__name__)


AZURE_OPENAI_ENDPOINT = os.environ.get(
    "AZURE_OPENAI_ENDPOINT",
    "https://tbbd-openai-sea-prd.cognitiveservices.azure.com/",
)
AZURE_OPENAI_DEPLOYMENT = os.environ.get(
    "AZURE_OPENAI_DEPLOYMENT",
    "gpt-4.1-mini",
)

_azure_openai_token_provider = get_bearer_token_provider(
    DefaultAzureCredential(),
    "https://cognitiveservices.azure.com/.default",
)

from openai import AzureOpenAI

_azure_openai_client = AzureOpenAI(
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
    azure_ad_token_provider=_azure_openai_token_provider,
    api_version="2024-10-21",
)
app.include_router(administrator_router)
app.include_router(administrator_activity_router)
app.include_router(activity_router)
app.include_router(administrator_organizations_router)
app.include_router(administrator_candidate_approvals_router)
app.include_router(administrator_candidate_roles_router)
app.include_router(employer_access_requests_router)
app.include_router(public_employer_access_requests_router)
app.include_router(candidate_router)
app.include_router(employer_router)
app.include_router(job_router)
app.include_router(job_compensation_router)
app.include_router(job_request_router)
app.include_router(application_router)
app.include_router(interview_router)
app.include_router(trade_test_router)
app.include_router(screening_router)
app.include_router(medical_examination_router)
app.include_router(visa_processing_router)
app.include_router(ticketing_router)
app.include_router(onboarding_router)
app.include_router(hiring_router)
app.include_router(user_profile_router)
app.include_router(recruitment_pipeline_router)
app.include_router(organization_router)
app.include_router(tasks_router)
app.include_router(notifications_router)
app.include_router(administrator_notifications_router)

_organization_repository = SqlOrganizationRepository()
_user_profile_repository = SqlUserProfileRepository()
_identity_mapping_repository = SqlExternalIdentityMappingRepository(
    _organization_repository._connection
)


def _resolve_application_user_id(principal):
    """Resolve a mapped Employer External ID to its canonical app user."""
    principal_id = str(principal.get("id") or "").strip()

    if not is_employer_external_principal(principal):
        return principal_id

    external_object_id = str(
        principal.get("object_id") or principal_id
    ).strip()

    if not external_object_id:
        raise HTTPException(
            status_code=403,
            detail="Employer external identity is incomplete",
        )

    mapping = _identity_mapping_repository.get_mapping(
        provider=TBBD_EMPLOYER_EXTERNAL_ID_PROVIDER,
        tenant_id=TBBD_EMPLOYER_EXTERNAL_ID_TENANT_ID,
        external_object_id=external_object_id,
    )

    if mapping is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Employer external identity has not been linked "
                "to an application account"
            ),
        )

    if str(mapping.get("status") or "").casefold() != "active":
        raise HTTPException(
            status_code=403,
            detail="Employer external identity mapping is not active",
        )

    application_user_id = str(
        mapping.get("application_user_id") or ""
    ).strip()

    if not application_user_id:
        raise HTTPException(
            status_code=403,
            detail="Employer identity mapping has no application user",
        )

    return application_user_id

@app.get("/api/me")
async def get_current_user(request: Request):
    principal = get_request_principal(request)

    if not principal:
        return {
            "authenticated": False,
            "user": None,
            "roles": [],
        }

    principal_id = principal.get("id") or ""
    principal_name = principal.get("email") or ""
    is_employer_identity = is_employer_external_principal(principal)
    user_id = _resolve_application_user_id(principal)

    # The verified Employer identity mapping is authoritative.
    # Do not replace its canonical ID with an email-based profile lookup.
    if not is_employer_identity:
        try:
            profile = _user_profile_repository.get_by_email(principal_name)
        except ValueError:
            candidate_audiences = principal.get("audiences") or []
            if isinstance(candidate_audiences, str):
                candidate_audiences = [candidate_audiences]

            candidate_audience_ids = {
                str(value).strip().lower()
                for value in candidate_audiences
                if value is not None and str(value).strip()
            }

            is_candidate_identity_for_email = (
                str(principal.get("tenant_id") or "").lower()
                == TBBD_EXTERNAL_ID_TENANT_ID.lower()
                and TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID.lower()
                in candidate_audience_ids
                and not is_employer_identity
            )

            if not is_candidate_identity_for_email:
                raise HTTPException(
                    status_code=409,
                    detail="Multiple user profiles match the signed-in email.",
                )

            # Keep the authenticated Candidate principal ID.
            # Candidate authorization is checked separately below.
            profile = None
        if profile is not None:
            user_id = profile.user_id


    claims = principal.get("claims", [])

    def claim_values(claim_type):
        requested = claim_type.casefold()
        values = set()

        if requested == "roles":
            raw_values = principal.get("roles") or []
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            values.update(
                str(value).strip()
                for value in raw_values
                if value is not None and str(value).strip()
            )
        elif requested == "groups":
            raw_values = principal.get("groups") or []
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            values.update(
                str(value).strip()
                for value in raw_values
                if value is not None and str(value).strip()
            )

        for claim in claims if isinstance(claims, (list, tuple)) else []:
            if not isinstance(claim, dict) or not claim.get("val"):
                continue
            actual = str(claim.get("typ") or "").strip().casefold()
            actual = actual.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
            if (
                actual == requested
                or (requested == "roles" and actual == "role")
            ):
                values.add(str(claim["val"]).strip())

        return values

    group_ids = set(claim_values("groups"))
    token_roles = set(claim_values("roles"))

    authorization_groups = {
        "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
        "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
        "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
        "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
    }

    # Candidate and Employer identities share a tenant but use different apps.
    is_external_id_identity = (
        str(principal.get("tenant_id") or "").lower()
        == TBBD_EXTERNAL_ID_TENANT_ID.lower()
    )

    candidate_audiences = principal.get("audiences") or []
    if isinstance(candidate_audiences, str):
        candidate_audiences = [candidate_audiences]

    candidate_audience_ids = {
        str(value).strip().lower()
        for value in candidate_audiences
        if value is not None and str(value).strip()
    }

    is_candidate_identity = (
        is_external_id_identity
        and TBBD_CANDIDATE_EXTERNAL_ID_CLIENT_ID.lower()
        in candidate_audience_ids
        and not is_employer_identity
    )

    # Candidate authorization still requires an application-role assignment.
    roles = set(token_roles) - {"Candidate"}
    for role, group_id in authorization_groups.items():
        if role != "Candidate" and group_id in group_ids:
            roles.add(role)

    if is_candidate_identity:
        try:
            candidate_role_active = (
                candidate_api._application_role_repository.has_role(
                    principal_id,
                    "Candidate",
                )
            )
        except Exception as ex:
            print(
                f"[ROLE LOOKUP FAILED] {type(ex).__name__}: {ex}",
                flush=True,
            )
            candidate_role_active = False

        if candidate_role_active:
            roles.add("Candidate")

    if (
        not roles
        and not is_external_id_identity
        and not is_employer_identity
    ):
        roles.add("Employee")

    memberships = _organization_repository.get_active_memberships(
        user_id
    )
    authorization_context = build_authorization_context(
        user_id=user_id,
        roles=roles,
        memberships=memberships,
    )

    return {
        "authenticated": True,
        "user": {
            "id": user_id,
            "email": principal_name,
            "name": next(
                iter(claim_values("name")),
                principal_name,
            ),
        },
        "roles": sorted(authorization_context.roles),
        "organization_ids": sorted(
            authorization_context.organization_ids
        ),
    }



@app.get("/api/organizations")
async def list_organizations(request: Request):
    principal = get_request_principal(request)

    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    principal_id = _resolve_application_user_id(principal)
    is_employer_identity = is_employer_external_principal(principal)
    claims = principal.get("claims", [])

    def claim_values(claim_type):
        requested = claim_type.casefold()
        values = set()

        if requested == "roles":
            raw_values = principal.get("roles") or []
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            values.update(
                str(value).strip()
                for value in raw_values
                if value is not None and str(value).strip()
            )
        elif requested == "groups":
            raw_values = principal.get("groups") or []
            if isinstance(raw_values, str):
                raw_values = [raw_values]
            values.update(
                str(value).strip()
                for value in raw_values
                if value is not None and str(value).strip()
            )

        for claim in claims if isinstance(claims, (list, tuple)) else []:
            if not isinstance(claim, dict) or not claim.get("val"):
                continue
            actual = str(claim.get("typ") or "").strip().casefold()
            actual = actual.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
            if (
                actual == requested
                or (requested == "roles" and actual == "role")
            ):
                values.add(str(claim["val"]).strip())

        return values

    group_ids = set(claim_values("groups"))
    token_roles = set(claim_values("roles"))

    authorization_groups = {
        "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
        "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
        "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
        "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
    }

    roles = set(token_roles)
    if is_employer_identity:
        roles.discard("Candidate")

    for role, group_id in authorization_groups.items():
        if group_id in group_ids and not (
            is_employer_identity and role == "Candidate"
        ):
            roles.add(role)

    memberships = _organization_repository.get_active_memberships(
        principal_id
    )

    authorization_context = build_authorization_context(
        user_id=principal_id,
        roles=roles,
        memberships=memberships,
    )

    if is_global_administrator(authorization_context):
        organizations = _organization_repository.list_active_organizations()
    elif (
        "HR Manager" in authorization_context.roles
        or "Employer Manager" in authorization_context.roles
        or "Employer" in authorization_context.roles
    ) and authorization_context.organization_ids:
        organizations = [
            organization
            for organization in _organization_repository.list_active_organizations()
            if organization.id in authorization_context.organization_ids
        ]
    else:
        raise HTTPException(
            status_code=403,
            detail="Organization access is required",
        )


    return {
    "organizations": [
        {
            "id": organization.id,
            "name": organization.name,
            "status": organization.status,
            "member_count": len(
                _organization_repository.list_members(
                    organization.id
                )
            ),
        }
        for organization in organizations
    ]
}

@app.get("/api/organizations/{organization_id}")
async def get_organization(organization_id: str, request: Request):
    principal = get_request_principal(request)

    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authenticated user identity is required",
        )

    principal_id = _resolve_application_user_id(principal)
    is_employer_identity = is_employer_external_principal(principal)

    claims = principal.get("claims", [])

    def claim_values(claim_type):
        requested = claim_type.casefold()
        values = set()

        if requested == "roles":
            raw_values = principal.get("roles") or []
        else:
            raw_values = principal.get("groups") or []

        if isinstance(raw_values, str):
            raw_values = [raw_values]

        if isinstance(raw_values, (list, tuple, set, frozenset)):
            values.update(
                str(value).strip()
                for value in raw_values
                if value is not None and str(value).strip()
            )

        for claim in claims if isinstance(claims, (list, tuple)) else []:
            if not isinstance(claim, dict) or not claim.get("val"):
                continue

            actual = str(claim.get("typ") or "").strip().casefold()
            actual = actual.rsplit("/", 1)[-1].rsplit(":", 1)[-1]

            if (
                actual == requested
                or (requested == "roles" and actual == "role")
            ):
                values.add(str(claim["val"]).strip())

        return values

    group_ids = set(claim_values("groups"))
    token_roles = set(claim_values("roles"))

    authorization_groups = {
        "Administrator": "2a75a7c1-e9b8-4c2d-aaed-aeba636a8a66",
        "HR Manager": "9a977cf0-7c9f-4024-9415-357a8a4292bc",
        "Employer Manager": "2f2e6a59-1e61-4467-8642-3a76cf8aa8d1",
        "Candidate": "443cfbbd-a0ca-4d61-a6ac-038551562b94",
    }

    roles = set(token_roles)
    if is_employer_identity:
        roles.discard("Candidate")

    for role, group_id in authorization_groups.items():
        if group_id in group_ids and not (
            is_employer_identity and role == "Candidate"
        ):
            roles.add(role)

    memberships = _organization_repository.get_active_memberships(
        principal_id
    )

    authorization_context = build_authorization_context(
        user_id=principal_id,
        roles=roles,
        memberships=memberships,
    )

    if not (
        is_global_administrator(authorization_context)
        or organization_id in authorization_context.organization_ids
    ):
        raise HTTPException(
            status_code=403,
            detail="User is not authorized for this organization",
        )

    organizations = _organization_repository.list_active_organizations()

    organization = next(
        (
            item
            for item in organizations
            if item.id == organization_id
        ),
        None,
    )

    if organization is None:
        raise HTTPException(
            status_code=404,
            detail="Organization not found",
        )

    return {
        "organization": {
            "id": organization.id,
            "name": organization.name,
            "status": organization.status,
        }
    }


@app.get("/healthz")
@app.head("/healthz")
def healthz():
    return {"status": "ok"}


BASE_DIR = Path(__file__).resolve().parent


def resolve_frontend_dist_dir(base_dir: Path) -> Path:
    """Select the Docker build output, falling back to the local dev build."""
    docker_dist = base_dir / "dist"
    if (docker_dist / "index.html").is_file():
        return docker_dist
    return base_dir / "frontend" / "dist"


DIST_DIR = resolve_frontend_dist_dir(BASE_DIR)


class FrontendAssets(StaticFiles):
    def __init__(self):
        super().__init__(directory=DIST_DIR / "assets", check_dir=False)
        self.fallback_directory = DIST_DIR / "assets"

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except Exception as error:
            from starlette.exceptions import HTTPException as StarletteHTTPException

            if not isinstance(error, StarletteHTTPException) or error.status_code != 404:
                raise

            fallback_root = self.fallback_directory.resolve()
            fallback_file = (fallback_root / path).resolve()
            if not fallback_file.is_relative_to(fallback_root) or not fallback_file.is_file():
                raise

            return FileResponse(fallback_file)


app.mount(
    "/assets",
    FrontendAssets(),
    name="assets",
)


@app.get("/favicon.png", include_in_schema=False)
def favicon():
    return FileResponse(DIST_DIR / "favicon.png")


@app.get("/")
def home():
    return FileResponse(DIST_DIR / "index.html")



@app.get("/workplace-hub.html", include_in_schema=False)
def workplace_hub_html_page():
    return FileResponse(DIST_DIR / "index.html")



@app.get("/employer-access-request")
def employer_access_request_page():
    page = DIST_DIR / "employer-access-request.html"
    if not page.is_file():
        page = BASE_DIR / "frontend" / "dist" / "employer-access-request.html"
    return FileResponse(page)


@app.get("/employer-access-request.html", include_in_schema=False)
def employer_access_request_html_page():
    return FileResponse(DIST_DIR / "employer-access-request.html")


@app.get("/employer-access.html", include_in_schema=False)
def employer_access_legacy_page():
    return FileResponse(DIST_DIR / "employer-access-request.html")


@app.get("/redirect.html")
def redirect_page():
    return FileResponse(DIST_DIR / "redirect.html")


def search_hr_documents(query: str):
    endpoint = os.environ.get("SEARCH_ENDPOINT")
    index_name = os.environ.get("SEARCH_INDEX")
    search_key = os.environ.get("SEARCH_KEY")

    if not endpoint:
        raise RuntimeError("SEARCH_ENDPOINT is not configured")

    if not index_name:
        raise RuntimeError("SEARCH_INDEX is not configured")

    if not search_key:
        raise RuntimeError("SEARCH_KEY is not configured")

    url = (
        f"{endpoint.rstrip('/')}/indexes/"
        f"{index_name}/docs/search"
        "?api-version=2024-07-01"
    )

    payload = {
        "search": query,
        "queryType": "semantic",
        "semanticConfiguration": "ks-tbbd-hr-policies-v2-semantic-configuration",
        "top": 5,
        "select": "uid,snippet_parent_id,doc_url,snippet"
    }

    response = requests.post(
        url,
        headers={
            "Content-Type": "application/json",
            "api-key": search_key,
        },
        json=payload,
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    results = []

    for item in data.get("value", []):
        doc_url = item.get("doc_url") or ""
        snippet = item.get("snippet") or ""

        # Extract a readable document name from the SharePoint path.
        document_name = doc_url.rsplit("/", 1)[-1] if doc_url else ""

        results.append(
            {
                "document": document_name,
                "source": doc_url,
                "score": item.get("@search.score"),
                "snippet": snippet,
            }
        )

    return results


def generate_workplace_answer(query: str, search_results: list[dict]) -> str:
    if not search_results:
        return (
            "I couldn't find relevant information in the available TBBD "
            "workplace policies."
        )

    context_parts = []
    for index, result in enumerate(search_results, start=1):
        document = result.get("document") or "TBBD HR Policy"
        snippet = result.get("snippet") or ""
        if not snippet:
            continue

        context_parts.append(
            f"Source {index}: {document}\n"
            f"{snippet}"
        )

    context = "\n\n".join(context_parts)

    if not context:
        return (
            "I couldn't find usable policy information for that question."
        )

    system_prompt = """
You are the TBBD Workplace Assistant.

Answer the employee's question using ONLY the supplied TBBD workplace
policy and knowledge excerpts.

Important rules:
- Answer the employee's actual question directly.
- Synthesize the relevant information instead of copying a whole document.
- If the question asks for a process, present the steps in a clear order.
- If the question asks who is responsible for each process step, map a
  role to a step only when the supplied sources explicitly connect that role
  to that specific step.
- A broad responsibility such as "HR â†’ Plan and manage training" must be
  reported only as "HR â†’ Plan and manage training". Do not add, explain, or
  interpret it as ownership of approval, assignment, monitoring, evaluation,
  or any other individual process step unless the source explicitly says so.
- Keep documented process steps and documented role responsibilities separate.
  Do not force every process step to have a named owner.
- If a process step has no explicitly documented owner, say "The policy does
  not specify a responsible role for this step."
- Never use phrases such as "implied", "presumably", "likely", or "also
  responsible" to fill a responsibility gap.
- Do not invent policies, responsibilities, deadlines, approvals, or
  procedures that are not supported by the supplied sources.
- If the sources do not contain enough information, say that clearly.
- Ignore raw document artifacts such as image references, markdown image
  links, SharePoint paths, figure references, or extraction metadata.
- Do not mention retrieval, embeddings, snippets, vector search, or
  internal system details.
- Keep the answer concise but complete.
"""

    response = _azure_openai_client.chat.completions.create(
        model=AZURE_OPENAI_DEPLOYMENT,
        messages=[
            {"role": "system", "content": system_prompt.strip()},
            {
                "role": "user",
                "content": (
                    f"Employee question:\n{query}\n\n"
                    f"Retrieved TBBD policy context:\n{context}"
                ),
            },
        ],
        temperature=0.2,
        max_tokens=700,
    )

    answer = response.choices[0].message.content
    return (answer or "").strip()


@app.post("/mcp")
async def handle_mcp(request: Request):
    # Authenticate before parsing or dispatching either MCP method.
    principal = get_request_principal(request)
    if not principal:
        raise HTTPException(
            status_code=401,
            detail="Authentication is required.",
        )

    # Only identities from the TBBD workforce tenant are eligible.
    if str(principal.get("tenant_id") or "").casefold() != (
        TBBD_TENANT_ID.casefold()
    ):
        raise HTTPException(
            status_code=403,
            detail="This identity is not authorized to use the workplace search.",
        )

    # External employer identities are explicitly outside this allowlist.
    if is_employer_external_principal(principal):
        raise HTTPException(
            status_code=403,
            detail="This identity is not authorized to use the workplace search.",
        )

    authorization_context = build_authorization_context_from_principal(
        principal,
        memberships=(),
    )
    if not has_any_role(
        authorization_context,
        {"Administrator", "HR Manager"},
    ):
        raise HTTPException(
            status_code=403,
            detail="This identity is not authorized to use the workplace search.",
        )

    request_id = 1
    try:
        body = await request.json()
        if not isinstance(body, dict):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": "Invalid request.",
            }

        request_id = body.get("id", 1)
        method = body.get("method")

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "tools": [
                        {
                            "name": "Semantic_Hybrid_Search",
                            "description": (
                                "Search TBBD HR policy documents in "
                                "Azure AI Search and return relevant "
                                "policy sources and snippets."
                            ),
                            "input_schema": {
                                "type": "object",
                                "properties": {
                                    "query": {
                                        "type": "string",
                                        "description": (
                                            "The employee's HR-related "
                                            "question to search for."
                                        ),
                                    }
                                },
                                "required": ["query"],
                            },
                        }
                    ]
                },
            }

        if method == "tools/call":
            params = body.get("params", {})
            if not isinstance(params, dict):
                params = {}
            arguments = params.get("arguments", {})
            if not isinstance(arguments, dict):
                arguments = {}

            raw_query = arguments.get("query", "")
            query = raw_query.strip() if isinstance(raw_query, str) else ""
            if not query:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": "Query is required.",
                }

            results = search_hr_documents(query)
            answer = generate_workplace_answer(query, results)
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "answer": answer,
                    "content": results,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": "Unknown method.",
        }

    except requests.HTTPError:
        logger.exception("MCP Azure AI Search request failed.")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": "The workplace knowledge search is temporarily unavailable.",
        }
    except Exception:
        logger.exception("MCP request failed.")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": "The workplace assistant could not process this request.",
        }

