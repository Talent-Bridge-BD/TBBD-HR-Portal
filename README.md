# TBBD HR Portal

**Talent Bridge BD – Human Resources Platform**

[![React](https://camo.githubusercontent.com/b18be3d442da7f5c0436e16f02b3c2834482740ca766ce62329f698209f6118f/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f46726f6e74656e642d526561637425323031392d3631444146423f6c6f676f3d7265616374266c6f676f436f6c6f723d626c61636b)](https://react.dev/) [![Vite](https://camo.githubusercontent.com/a1e17920271f040e448f3c773980b1037d0a1534f6b1d7a85e118c0a3f621ecc/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f4275696c642d566974652d3634364346463f6c6f676f3d76697465266c6f676f436f6c6f723d7768697465)](https://vite.dev/) [![Python](https://camo.githubusercontent.com/b8085e8806099dbfda4f888c6f19d82d870a329945b9edea38c48acc9ee4ab1/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f507974686f6e2d332e31312d3337373641423f6c6f676f3d707974686f6e266c6f676f436f6c6f723d7768697465)](https://www.python.org/) [![FastAPI](https://camo.githubusercontent.com/813c1f1642dbff177831063cc5cacd57cfd0fd10568bbf0076897318b2f29aa1/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f4261636b656e642d466173744150492d3030393638383f6c6f676f3d66617374617069266c6f676f436f6c6f723d7768697465)](https://fastapi.tiangolo.com/) [![Microsoft Azure](https://camo.githubusercontent.com/0cb455dcca5bd216c675183addb0b886eb0b0cec06467439696d686461d31c4f/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f436c6f75642d4d6963726f736f6674253230417a7572652d3030373844343f6c6f676f3d6d6963726f736f6674617a757265266c6f676f436f6c6f723d7768697465)](https://azure.microsoft.com/) [![Microsoft Entra ID](https://camo.githubusercontent.com/5cc9051ee6ad2b124cf15ee029a0bd1a238a6e24f15a1cdae15546d6535fb8c0/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f4964656e746974792d4d6963726f736f6674253230456e74726125323049442d3545354535453f6c6f676f3d6d6963726f736f6674266c6f676f436f6c6f723d7768697465)](https://www.microsoft.com/security/business/microsoft-entra) [![Docker](https://camo.githubusercontent.com/307cd7ce7f6e11db8add6b3f78fac61b8f490f1c6b65f435d4169b6f3a833b69/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f436f6e7461696e65722d446f636b65722d3234393645443f6c6f676f3d646f636b6572266c6f676f436f6c6f723d7768697465)](https://www.docker.com/) [![Status](https://camo.githubusercontent.com/c96536eab3d732deb06fdaf283a0075f893fe03df44356b281940e42b3a5ca05/68747470733a2f2f696d672e736869656c64732e696f2f62616467652f50726f6a6563742d416374697665253230446576656c6f706d656e742d6f72616e6765)](https://github.com/Talent-Bridge-BD/TBBD-HR-Portal)

The **TBBD HR Portal** is a unified digital workplace for recruitment, candidate services, employer access, and internal HR operations. It provides secure access for candidates, employers, HR personnel, and administrators through a modern Workplace Hub hosted on Microsoft Azure.

**Repository:** [Talent-Bridge-BD/TBBD-HR-Portal](https://github.com/Talent-Bridge-BD/TBBD-HR-Portal)

**Live Portal:** [https://portal.talentbridgebd.com](https://portal.talentbridgebd.com)

---

## Table of Contents

- [Overview](#overview)
- [About Talent Bridge BD](#about-talent-bridge-bd)
- [Workplace Hub](#workplace-hub)
- [Platform Capabilities](#platform-capabilities)
- [Technology Stack](#technology-stack)
- [Solution Architecture](#solution-architecture)
- [Core Application Architecture](#core-application-architecture)
- [Azure Infrastructure](#azure-infrastructure)
- [Authentication and Authorization](#authentication-and-authorization)
- [Enterprise AI Environment](#enterprise-ai-environment)
- [Security and Access Controls](#security-and-access-controls)
- [Repository Structure](#repository-structure)
- [Local Development Setup](#local-development-setup)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [API Documentation](#api-documentation)
- [Testing and Quality Assurance](#testing-and-quality-assurance)
- [CI and Development Workflows](#ci-and-development-workflows)
- [Deployment and Operations](#deployment-and-operations)
- [Operational Status and Known Limitations](#operational-status-and-known-limitations)
- [Documentation Principles](#documentation-principles)
- [Contributing](#contributing)
- [License](#license)
- [Project Information](#project-information)

---

## Overview

The **TBBD HR Portal** is the centralized human resources and workforce management platform developed for **Talent Bridge BD (TBBD)**.

The platform brings together candidate-facing services, employer-facing recruitment workflows, and internal HR operations within one application. It uses React, FastAPI, Microsoft Azure services, and Microsoft identity technologies.

### Main Objectives

- Provide a centralized digital platform for candidates and employers.
- Support recruitment and workforce management workflows.
- Facilitate employer access requests and recruitment requirements.
- Manage candidate information and recruitment-related activities.
- Support internal HR operations and administrative management.
- Apply role-based access controls across application areas.
- Provide secure authentication and API access.
- Integrate with approved Microsoft Azure and enterprise services.

## About Talent Bridge BD

**Talent Bridge BD (TBBD)** is a recruitment and workforce solutions initiative of **Loyal Trade Management Ltd**.

The initiative focuses on connecting skilled Bangladeshi professionals and workers with employment opportunities in international markets. The TBBD HR Portal provides the digital foundation for recruitment services, employer engagement, candidate management, and internal HR operations.

### Platform Relationship

- **Loyal Trade Management Ltd:** Parent organization.
- **Talent Bridge BD:** Recruitment and workforce solutions initiative.
- **TBBD HR Portal:** Centralized digital platform supporting the initiative.
- **TBBD Workplace Hub:** Unified access point for the platform's user journeys.

## Workplace Hub

The public Workplace Hub provides four approved access options:

1. **Candidate Sign In**
2. **New Candidate Registration**
3. **Employer Access Request & Sign In**
4. **Staff & Administrator Sign In**

These four access options support three primary application areas:

- Candidate
- Employer
- Staff & Administrator

The approved four-card design, wording, and access structure must be preserved. The Staff & Administrator area provides HR and administrative operational functionality; it is not a separate public Employee Portal.

## Platform Capabilities

- Candidate Registration and Sign In
- Employer Access and Workforce Management
- Recruitment and Talent Acquisition
- Human Resources Operations
- Administrative Management
- Enterprise Knowledge Access
- Enterprise AI Integration
- AI-Assisted Workplace Services
- Workforce Intelligence
- Secure Identity and Access Management

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite |
| Backend | Python 3.11, FastAPI |
| Workforce Identity | Microsoft Entra ID |
| External Identity | Microsoft Entra External ID |
| Application Hosting | Azure App Service |
| Database | Azure SQL Database |
| Networking | Azure Front Door Premium, Private Link, Private DNS |
| Monitoring | Azure Monitor, Application Insights, Log Analytics |
| DevOps | GitHub, Azure DevOps |
| Containerization | Docker |

Useful documentation: [React](https://react.dev/), [Vite](https://vite.dev/), [Python](https://docs.python.org/3/), [FastAPI](https://fastapi.tiangolo.com/), [Microsoft Azure](https://learn.microsoft.com/azure/), [Microsoft Entra](https://learn.microsoft.com/entra/), and [Docker](https://docs.docker.com/).

## Solution Architecture

The Portal's core application architecture is separated from the wider TBBD enterprise AI ecosystem.

```text
USERS
  |
  v
AZURE FRONT DOOR PREMIUM
  |
  v
TBBD HR PORTAL
  |
  +-- React / Vite Frontend
  |
  +-- Python / FastAPI Backend
  |
  +-- Microsoft Entra ID
  |
  +-- Microsoft Entra External ID
  |
  +-- Azure SQL Database
  |
  +-- Authorized Enterprise Integrations
          |
          v
      ENTERPRISE AI ECOSYSTEM
          |
          +-- COPILOT STUDIO
          |     |
          |     +-- TBBD Workplace Assistant
          |           |
          |           +-- TBBD HR Copilot
          |           +-- TalentBot-AI
          |           +-- TBBD Knowledge Hub
          |           +-- Work IQ
          |           +-- Invoke TBBD TalentAI Agent
          |
          +-- AZURE AI FOUNDRY
                |
                +-- TBBD-TalentAI
                      |
                      +-- Azure AI Search
                      |
                      +-- MCP Integration
                            |
                            +-- TBBD-HR-Copilot
                                App Service
```

This diagram represents the intended logical architecture. Individual connections, permissions, and runtime dependencies must be verified independently.

### Core Application Components

| Component | Responsibility |
|---|---|
| Frontend | React and Vite user interface |
| Backend | Python FastAPI APIs, business logic, and authorization |
| Identity | Microsoft Entra ID and External ID |
| Database | Azure SQL Database |
| Application Hosting | Azure App Service |
| Public Delivery | Azure Front Door Premium |
| Monitoring | Azure Monitor, Application Insights, and Log Analytics |
| CI/CD | GitHub and Azure DevOps |

## Core Application Architecture

The application uses a frontend and backend architecture.

### Frontend

The frontend is developed with React and Vite. Its responsibilities include:

- User interface rendering and navigation.
- User interactions and form handling.
- Authentication integration.
- API communication.
- Role-aware application experiences.

### Backend

The backend is developed with Python and FastAPI. Its responsibilities include:

- REST API endpoints and business logic.
- Authentication and authorization enforcement.
- Database operations and data validation.
- Recruitment and HR workflows.
- Integration with supporting Azure services.

### Database

Azure SQL is used for relational application data. The backend accesses SQL Server-compatible database services through the application's established data-access patterns.

### Application Hosting

Previously observed production hosting configuration:

| Property | Value |
|---|---|
| App Service | `TBBD-HR-Portal` |
| Resource Group | `TBBD-HR-Portal-RG` |
| Primary Hostname | `portal.talentbridgebd.com` |
| Azure Hostname | `tbbd-hr-portal.azurewebsites.net` |
| Startup Command | `./start.sh` |
| Application Port | `8000` |

Historical deployment image:

```text
tbbd-hr-portal:four-card-access-alignment-20261116-amd64
```

This historical reference does not establish the currently active production image, deployment revision, or runtime status. Current deployment status must be verified independently.

## Azure Infrastructure

The Portal utilizes or has previously identified the following Azure services:

- Azure App Service
- Azure SQL Database
- Azure Managed Identity
- Azure Front Door Premium
- Azure Networking and Private Connectivity
- Private Endpoints and Private DNS, where configured
- Azure Monitor
- Application Insights
- Log Analytics
- Azure AI Search and Azure AI Services for supporting enterprise AI capabilities

### Database Configuration

Previously observed database configuration:

| Property | Value |
|---|---|
| SQL Server | `tbbd-sql-sea` |
| Database | `tbbd-hr-db` |
| Managed Identity | `TBBD-HR-Portal` |
| Previously Observed Roles | `db_datareader`, `db_datawriter` |

A previous inspection found the database in a paused state. Current availability, connectivity, query execution, and application transaction functionality require separate verification.

Azure resource existence does not independently establish successful application integration or functionality.

## Authentication and Authorization

The platform uses separate identity systems:

- **Workforce users:** Microsoft Entra ID.
- **Candidates:** Microsoft Entra External ID.
- **Employers:** The Employer Access Request & Sign In workflow.

Authentication establishes user identity. Authorization independently determines which resources, organizations, records, and operations the authenticated user may access.

### Application Roles

Identified application roles include:

- Administrator
- HR Manager
- Employer Manager
- Candidate

Workforce and external identity groups are mapped to application roles through backend authorization logic.

### Employer Access and Organization Authorization

Employer authentication and application-account linking are separate processes.

Employer access must honor the configured identity provider, required group membership, active identity mappings, organization membership, and approved permissions.

The Employer Manager role requires membership in the configured `TBBD-Employer-Managers` group. Membership in the separate `TBBD-Employers` group does not substitute for this requirement.

An external identity must have an active mapping to a canonical application user account. Active application memberships determine eligible organization-level access. Email-address matching alone does not establish an authorized Employer account relationship.

### Authorization Principles

- Backend authorization is authoritative.
- Frontend visibility or successful authentication must never independently grant access to protected backend resources.
- Users may access only authorized application areas and records.
- Employer access must be restricted to eligible organizations and active memberships.
- Candidate access remains governed by candidate-specific authorization.
- The application's `Administrator` role is distinct from the Microsoft Entra directory role `Global Administrator`.

### Administrative and Automation Identities

Administrative and automation identities are separate from application runtime identities:

- `TBBD-Admin` is used for governance, repository administration, enterprise security, policy, access management, and platform configuration.
- `TBBD-Bot` is used for approved automation, CI/CD, repository maintenance, and operational workflows.

Detailed tenant information, application identifiers, group mappings, and authentication implementation details should be maintained in the relevant architecture documentation and must not expose credentials or secrets.

## Enterprise AI Environment

TBBD maintains a broader enterprise AI ecosystem supporting workplace assistance, HR knowledge retrieval, recruitment intelligence, enterprise search, automation, MCP-based integrations, and workforce intelligence.

These services are supporting capabilities and are not automatically dependencies of the Portal's core runtime.

### TBBD Workplace Assistant

TBBD Workplace Assistant is the primary enterprise conversational assistant configured in Microsoft Copilot Studio.

Previously observed configuration:

| Property | Configuration |
|---|---|
| Agent | TBBD Workplace Assistant |
| Status | Published |
| Model | Claude Sonnet 4.6 |
| Channels | Microsoft Teams and Microsoft 365 |

Its purpose is to provide a unified workplace assistance interface and coordinate access to specialized TBBD enterprise agents and approved capabilities.

**Configured connected agents:**

- TBBD HR Copilot
- TalentBot-AI
- TBBD Knowledge Hub

**Additional configured tools:**

- Work IQ
- Invoke TBBD TalentAI Agent

TBBD-TalentAI is listed separately as an invoked tool, not among the three connected agents. Actual invocation paths, permissions, and successful execution must be verified independently.

### TBBD HR Copilot

TBBD HR Copilot is a specialist HR assistance agent.

Its intended responsibilities include:

- Leave Policies
- Attendance Guidance
- Employee Onboarding
- Employee Lifecycle Support
- Benefits and Compensation Information
- Workplace Policies
- HR Procedures
- Employee Support

**Important distinction:** TBBD HR Copilot is not the same component as the Azure App Service named `TBBD-HR-Copilot`. The similarly named agent and infrastructure service must not be assumed to be directly integrated without separate verification.

### TalentBot-AI

TalentBot-AI focuses on recruitment and talent acquisition.

Its intended responsibilities include:

- Recruitment Operations
- Candidate Sourcing and Management
- Employer Requirements
- Hiring Workflows
- Workforce Planning
- Recruitment Support

Candidate and employer information remains subject to authorization, privacy, and organizational access controls.

### TBBD Knowledge Hub

TBBD Knowledge Hub specializes in enterprise knowledge and organizational information.

Its intended responsibilities include:

- HR Policies
- Standard Operating Procedures
- Governance Documents
- Enterprise Documentation
- Knowledge Articles
- Organizational Guidance
- Approved Reference Materials

Current and approved enterprise documentation should take priority over outdated, duplicated, or unverified information.

### TBBD-TalentAI

TBBD-TalentAI is the Azure AI Foundry-oriented enterprise AI agent and integration capability.

Its intended responsibilities include:

- Azure AI Foundry Agents
- Enterprise AI Search
- Knowledge Retrieval
- MCP Integrations
- AI-Powered Automation
- Enterprise Intelligence
- Approved AI Workflows

TalentBot-AI and TBBD-TalentAI have different responsibilities and should not be treated as interchangeable systems. TalentBot-AI focuses on recruitment operations, whereas TBBD-TalentAI focuses on Foundry-based intelligence, AI integration, and MCP-connected capabilities.

### Azure AI Search

Previously observed search service: `tbbd-ai-search-engine`.

| Property | Observed Configuration |
|---|---|
| Region | Southeast Asia |
| Tier | Basic |
| Replicas | 1 |
| Partitions | 1 |
| Observed Index Count | 13 |

Primary HR policy index: `ks-tbbd-hr-policies-v2-index`.

| Property | Configuration |
|---|---|
| Embedding Model | `text-embedding-3-small` |
| Vector Dimensions | 1536 |
| Vector Algorithm | HNSW |
| Distance Metric | Cosine |
| Semantic Configuration | `ks-tbbd-hr-policies-v2-semantic-configuration` |

Previously observed indexers:

- `ks-azureblob-indexer`
- `ks-tbbd-hr-policies-v2-indexer`

Hybrid text and vector retrieval returned relevant HR policy documents during validation. Successful retrieval tests do not independently prove complete integration with every conversational AI agent.

### Azure AI Foundry and OpenAI

Previously identified Foundry resources:

| Property | Resource |
|---|---|
| Foundry Project | `TBBD-TalentAI-Automation` |
| Agent | `TBBD-TalentAI` |
| Agent Version | `v60` |
| Knowledge Resource | `tbbd-hr-knowledgebase-v2` |

Previously identified Azure AI Services account: `TBBD-OpenAI-SEA-PRD`.

**Resource group:** `TBBD-AI-Services-RG`

Previously identified model deployments:

- `gpt-4.1-mini`
- `text-embedding-3-small`

A previous chat-completion test using `gpt-4.1-mini` returned HTTP 200. This establishes successful execution of that specific inspected model test; it does not establish that every model deployment, knowledge resource, or agent is currently connected or operational.

Copilot Studio's TBBD Workplace Assistant and the Azure AI Foundry TBBD-TalentAI agent are separate components with different configuration and invocation mechanisms.

### MCP Service

A dedicated Model Context Protocol (MCP) service is hosted through Azure App Service.

Previously observed configuration:

| Property | Configuration |
|---|---|
| App Service | `TBBD-HR-Copilot` |
| Resource Group | `TBBD-HR-Apps-SEA-RG` |
| Framework | FastAPI |
| Runtime | Python 3.11.18 |
| MCP Endpoint | `/mcp` |
| Advertised Tool | `Semantic_Hybrid_Search` |

The intended integration is with the Azure AI Foundry-based TBBD-TalentAI agent. The actual invoking agent and integration paths must be verified separately.

The MCP service should not automatically be considered a dependency of TBBD HR Copilot or TBBD Workplace Assistant merely because these agents belong to the same enterprise AI ecosystem.

#### Azure Front Door and Private Link

Previously observed configuration:

| Property | Configuration |
|---|---|
| Route | `TBBD-HR-Copilot-Route` |
| Route Pattern | `/copilot/*` |
| Origin Group | `TBBD-HR-Copilot-OriginGroup` |
| Origin | `TBBD-HR-Copilot-Origin` |
| Private Link | Enabled |
| Target Resource | `TBBD-HR-Copilot` |
| Target Subresource | `sites` |
| Region | Southeast Asia |

The Private Endpoint Connection was previously observed as `Succeeded`, with no outstanding actions.

#### MCP Connectivity Validation

**Validation date:** 5 December 2026

**Test endpoint:** [TBBD Copilot Front Door endpoint](https://tbbd-frontdoor-gue4h8bdcehrajdm.z03.azurefd.net/copilot/)

Observed response:

```json
{
  "status": "MCP server running"
}
```

This confirms that the tested HTTPS request reached an endpoint returning the expected health response through the configured Front Door route at the time of inspection.

It does not independently establish:

- MCP protocol initialization.
- Tool discovery.
- Tool invocation.
- Azure AI Search execution through the deployed tool.
- Foundry agent execution.
- End-to-end response generation.

These capabilities require separate verification. Endpoint availability must not be presented as proof of complete AI-agent integration.

### Additional AI Infrastructure

Previously identified Container Apps:

- `tbbd-talentai-agent-sea`
- `tbbd-talentbot-ai-sea`

Container Apps environment: `tbbd-mcp-env-sea`.

Their actual deployment relationships, application responsibilities, service dependencies, and invocation paths must be verified from deployment configuration and application telemetry. Resource names alone are not sufficient evidence of runtime responsibilities.

## Security and Access Controls

The platform's security architecture includes or has previously identified:

- Microsoft Entra Authentication
- Backend Authorization Enforcement
- Azure Front Door
- Private Endpoint Connectivity
- GitHub CodeQL
- Dependabot
- Secret Scanning
- Automated Testing
- Azure DevOps CI/CD

The current execution and enforcement status of individual controls should be confirmed through their respective configurations and monitoring evidence.

### Security Principles

- Authentication and authorization must remain separate.
- Backend authorization is authoritative.
- Access must follow least-privilege principles.
- Candidate and employer information must remain protected.
- Sensitive employee and organizational information must be appropriately restricted.
- Credentials, passwords, access tokens, API keys, and secrets must never be included in documentation.

## Repository Structure

The repository contains the frontend, backend, application services, tests, documentation, configuration, and development automation.

The following is a representative structure; use the current repository as the source of truth for exact paths and filenames.

```text
TBBD-HR-Portal/
├── frontend/
│   ├── public/
│   ├── src/
│   ├── package.json
│   └── vite.config.js
├── documentation/
│   ├── architecture/
│   ├── development/
│   ├── governance/
│   ├── operations/
│   └── roadmap/
├── .github/
│   └── workflows/
├── tests/
├── main.py
├── requirements.txt
├── Dockerfile
├── start.sh
├── azure-pipelines.yml
├── SECURITY.md
├── LICENSE
└── README.md
```

## Local Development Setup

The following instructions describe the general local development environment. Use the repository's current configuration files and scripts if they differ from these examples.

### Prerequisites

- Git
- Python 3.11
- Node.js and npm versions compatible with the frontend lockfile and project configuration
- Docker Desktop, if using container-based development
- Access to the required development database and Azure resources

### Clone the Repository

```bash
git clone https://github.com/Talent-Bridge-BD/TBBD-HR-Portal.git
cd TBBD-HR-Portal
```

### Install Frontend Dependencies

```bash
cd frontend
npm install
```

### Set Up Backend Dependencies

From the repository root:

```bash
python3.11 -m venv .venv
```

Activate the virtual environment.

**macOS / Linux:**

```bash
source .venv/bin/activate
```

**Windows PowerShell:**

```powershell
.venv\Scripts\Activate.ps1
```

Install backend dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

The application requires environment-specific configuration for local development and deployment.

Configuration may include:

- Database connection settings.
- Workforce Microsoft Entra application configuration.
- Candidate external identity provider configuration.
- Employer external identity provider configuration.
- Azure service endpoints and identity settings.
- Azure Storage configuration.
- Azure AI Search configuration.
- Azure AI Services configuration.
- Email service configuration.
- Application environment settings.

Use the repository's existing environment configuration template and deployment documentation to identify exact variable names.

### Security Requirements

- Do not commit secrets or credentials.
- Do not publish database connection strings.
- Do not store client secrets in frontend code.
- Do not expose access tokens in logs.
- Use secure configuration mechanisms for deployed environments.
- Keep local environment files out of source control.
- Use managed identity where configured and supported.

## Running the Application

### Start the Backend

From the repository root, with the Python virtual environment activated:

```bash
uvicorn main:app --reload
```

The backend development server will normally be available at:

`http://127.0.0.1:8000`

Use the application's configured startup module and command if they differ.

### Start the Frontend

Open another terminal:

```bash
cd frontend
npm run dev
```

Vite will display the local frontend address in the terminal. Open that address in your browser.

### Local Development Notes

Some authentication and Azure-dependent functionality may require access to configured cloud resources and identity providers. Local development environments may not provide the same authentication and network access as the deployed Azure environment.

## API Documentation

FastAPI provides interactive API documentation when the backend is running and the documentation endpoints are enabled.

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`

These interfaces can be used to inspect available API endpoints, request schemas, and response models. API access remains subject to the application's authentication and authorization requirements.

## Testing and Quality Assurance

The project uses automated backend tests, frontend build validation, and repository quality checks.

Previously recorded validation:

- Backend test run on 3 December 2026: **297 passed in 7.35 seconds**.
- Frontend production build: previously completed successfully.

These are historical validation results, not a guarantee that the current working tree or production deployment has passed the same checks.

Run the validation commands defined by the current repository and CI configuration before submitting changes.

## CI and Development Workflows

The development and CI/CD environment includes:

- GitHub
- Azure DevOps
- `TBBD-Agent-Pool`
- `TBBD-Mac-Agent-01-ARM-native`
- Python 3.11
- Node.js
- Docker

Previously identified pipeline activities include backend automated testing, frontend production building, frontend distribution packaging, and CI/CD validation.

Successful tests and builds do not independently establish successful production deployment or current production functionality.

Trivy must not be described as active unless its workflow has been enabled and verified.

## Deployment and Operations

The production application has previously been identified with the following hosting resources:

- Azure App Service: `TBBD-HR-Portal`
- Resource group: `TBBD-HR-Portal-RG`
- Primary hostname: `portal.talentbridgebd.com`
- Azure hostname: `tbbd-hr-portal.azurewebsites.net`
- Startup command: `./start.sh`
- Application port: `8000`

The current production image, deployment revision, Front Door configuration and origin health, SQL connectivity, identity configuration, and application-level functionality must be verified independently before being described as current operational status.

## Operational Status and Known Limitations

### Core Application

- The Portal's core application architecture and approved four-card Workplace Hub are established.
- Separate identity flows support workforce, candidate, and employer access.
- Backend authorization remains authoritative.
- Current production image and deployment revision require independent verification.
- SQL availability and application connectivity require current verification.

### Enterprise AI

- TBBD Workplace Assistant is configured as the primary Copilot Studio enterprise assistant.
- TBBD HR Copilot, TalentBot-AI, and TBBD Knowledge Hub are listed as connected specialist agents.
- TBBD-TalentAI is listed separately as an invoked tool.
- The Azure AI Foundry agent and Copilot Studio assistant are separate components.
- Azure AI Search hybrid retrieval was independently tested successfully.
- The MCP service is intended to support the Foundry-based TBBD-TalentAI integration.
- Complete MCP-to-Foundry-agent execution has not yet been established by the available evidence.
- The similarly named HR Copilot agent and MCP-hosting App Service must not be treated as the same component.

### Infrastructure and Operations

- Front Door connectivity was previously observed successfully during a recovery inspection.
- Current origin health and Private Link status require fresh verification.
- Container Apps deployment relationships require inspection.
- Resource availability and application-level functionality must be assessed separately.

## Documentation Principles

This repository follows these principles:

1. Distinguish deployed resources from operational integrations.
2. Distinguish historical observations from current status.
3. Do not claim functionality solely because an Azure resource exists.
4. Do not confuse endpoint availability with successful end-to-end execution.
5. Preserve the approved four-card Workplace Hub.
6. Respect authentication, authorization, and privacy requirements.
7. Maintain separation between the Portal's core runtime and the wider AI ecosystem.
8. Document the actual responsibilities of Workplace Assistant and its specialist agents.
9. Distinguish the MCP-hosting App Service from the Copilot Studio HR Copilot agent.
10. Never include credentials, passwords, access tokens, secrets, or API keys in documentation.

## Contributing

Contributions should follow the repository's development and review procedures.

Before submitting changes:

1. Review the existing application architecture.
2. Understand the relevant authentication and authorization requirements.
3. Follow the established coding conventions.
4. Test affected functionality.
5. Run the relevant build and validation checks.
6. Review changes for security and configuration issues.
7. Submit a pull request with a clear description of the changes.

Changes affecting authentication, authorization, database access, or security-sensitive functionality should receive particular attention during review.

## License

Refer to the repository's `LICENSE` file for applicable licensing terms.

## Project Information

**Project:** Talent Bridge BD – TBBD HR Portal

**Repository:** [Talent-Bridge-BD/TBBD-HR-Portal](https://github.com/Talent-Bridge-BD/TBBD-HR-Portal)

**Live Portal:** [portal.talentbridgebd.com](https://portal.talentbridgebd.com)

**Last evidence review:** 5 December 2026

**Documentation scope:** Application Architecture, Workplace Hub, Authentication and Authorization, Azure Infrastructure, Enterprise AI Integrations, Azure AI Search, Azure AI Foundry, MCP Services, Security and Access Controls, Development, CI/CD, and Operational Evidence.

---

**Maintained by Talent Bridge BD (TBBD)**
A recruitment and workforce solutions initiative of Loyal Trade Management Ltd.
