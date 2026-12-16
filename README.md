<div align="center">

# 🇩🇿 DZ-Investigate AI

### 🛡️ AI-powered investigation support for Algerian banking teams

<p><strong>Turn synthetic monitoring alerts into structured, evidence-backed investigations.</strong></p>

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Open%20App-8B1238?style=for-the-badge&logo=vercel&logoColor=white)](https://frontend-pied-three-95.vercel.app/)
![AIpreneur Hackathon](https://img.shields.io/badge/AIpreneur-Hackathon-F4A62A?style=for-the-badge)
[![Human Review](https://img.shields.io/badge/Human-Review%20Required-176B5B?style=for-the-badge)](#human-review-privacy-and-limitations)

<br />

**React · FastAPI · PostgreSQL · LangGraph · Groq**

</div>

---

DZ-Investigate AI is a decision-support platform for banking analysts who review fraud and anti-money laundering and counter-financing of terrorism (AML/CFT) alerts. It brings alerts, customer and transaction context, evidence, regulatory research, investigation activity, and report review into one workspace.

The platform is designed to help analysts organize an investigation and prepare a reviewable report. AI output is a draft: analysts verify evidence and make the final decisions. The demonstration uses fictional, synthetic banking data.

🎓 Built for the **AIpreneur Hackathon** by **Guerroudji Djmale Eddin Yasser** and **Nasri Mohamed Amine**, members of the **AI & Robotics Club, University of Saïda**.

> **🚀 Try the live demo:** [frontend-pied-three-95.vercel.app](https://frontend-pied-three-95.vercel.app/)

## Prototype preview

<p align="center">
  <img src="image/Screenshot%202026-12-16%20051243.png" alt="Investigation desk dashboard with alert metrics and transaction activity" width="100%" />
</p>
<p align="center"><em>Dashboard · Prototype screenshot</em></p>

| Alert review | Investigation workspace |
| --- | --- |
| <img src="image/Screenshot%202026-12-16%20051312.png" alt="Searchable alert queue with categories, priorities, and statuses" width="100%" /> | <img src="image/Screenshot%202026-12-16%20051420.png" alt="Investigation workspace showing alert details and AI agent activity" width="100%" /> |

## Contents

- [Why this project](#why-this-project)
- [How an investigation works](#how-an-investigation-works)
- [Features](#features)
- [System architecture](#system-architecture)
- [Data and AI](#data-and-ai)
- [Human review, privacy, and limitations](#human-review-privacy-and-limitations)
- [Run the application](#run-the-application)
- [Local development](#local-development)
- [Repository guide](#repository-guide)
- [Documentation and current scope](#documentation-and-current-scope)
- [Team](#team)

## Why this project

Financial crime analysts may need to connect a monitoring alert to transactions, customer records, supporting documents, related activity, and applicable rules. That evidence can be spread across different systems and records. DZ-Investigate AI demonstrates a unified workspace that helps an analyst inspect those sources, track investigation steps, identify missing information, and prepare a report with references that can be checked.

The project is a hackathon prototype and research demonstration. It does not make determinations of criminal conduct, replace bank controls, or provide legal advice.

## How an investigation works

1. **Review the alert.** The dashboard summarizes synthetic monitoring activity. The alert queue can be searched and filtered by status, priority, and category.
2. **Open an investigation.** The workspace shows the alert trigger, customer and account context, observation window, and the historical cutoff used to scope available evidence.
3. **Inspect evidence.** Analysts can review transactions, documents, financial relationships, regulatory material, hypotheses, and related cases. Evidence tools are scoped to the investigation and its cutoff.
4. **Track the workflow.** The investigation workflow runs specialist steps and records tool activity and events. Analysts can inspect the plan, outcomes, missing information, and verification history.
5. **Review the report.** The system assembles a draft with evidence references. An authorized analyst can edit, validate, and export the report. AI findings and analyst amendments are kept distinguishable.

The application includes a dashboard, alerts and investigations, a fraud investigation workspace, customers, transactions, financial graph, regulatory intelligence, evidence and document centers, reports, audit trail, analytics, and settings. Available screens depend on the signed-in role.

## Features

### Alert monitoring

The monitoring dashboard provides a summary of synthetic alerts, open and reviewed investigations, transaction activity, and payment-channel distribution. Alert rules generate explainable signals from the synthetic ledger. An alert indicates activity for review; it does not establish wrongdoing.

### Investigation workspace

An investigation gathers a selected alert and its scoped context. Workspace tabs expose the investigation plan, customer and transaction details, financial graph, regulations, evidence, hypotheses, related cases, timeline, and assistant. The case is associated with an alert and a cutoff so that later records do not silently become evidence for an earlier investigation.

### Historical evidence tools

The backend provides typed, allowlisted tools for retrieving synthetic operational evidence, performing exact calculations, checking evidence references, and saving controlled draft content. Read operations use scoped contexts and read-only database transactions. Tool output follows defined input and output contracts.

### Regulatory intelligence

The regulatory pipeline acquires and indexes official source documents, extracts page text and legal structure, and supports lexical or optional hybrid retrieval. The regulatory assistant can produce citation-checked answers from retrieved passages. Search results and citations should be checked against the source document, and qualified compliance or legal review is required before institutional use.

### Investigation workflow and reports

LangGraph coordinates the bounded investigation workflow. Specialist steps can examine customer, transaction, compliance, and evidence questions. Checkpoints and persisted events support progress review and recovery. The report writer produces a draft for human review; the system is intended to preserve evidence provenance and uncertainty rather than make an autonomous decision.

### Investigation planning and temporal review

The V2 workspace adds rule-specific investigation checks, persisted plan history, evidence re-verification, cutoff-bound snapshots and replay, and related cases based on exact shared alert entities. See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for implemented features and open V2 work.

## System architecture

```mermaid
flowchart LR
    Analyst[Analyst in browser] --> Web[React and TypeScript frontend]
    Web -->|Authenticated API requests| API[FastAPI portal]
    API --> DB[(PostgreSQL and pgvector)]
    API --> Tools[Scoped investigation tools]
    Tools --> DB
    API --> Workflow[LangGraph investigation workflow]
    Workflow --> LLM[Groq model provider, optional]
    API --> RAG[Regulatory retrieval]
    RAG --> DB
    API --> Storage[Document storage]
```

### Frontend

The frontend is a React single-page application written in TypeScript and built with Vite. It contains the portal screens, reusable interface components, API services, and investigation workspace. It communicates with the backend over HTTP and uses persisted event updates for investigation progress.

### Backend

The Python backend uses FastAPI for system and authenticated portal APIs. Pydantic defines request and response contracts. SQLAlchemy manages database access and Alembic tracks schema changes. The backend owns authentication/session handling, investigation workflows, evidence tools, regulatory retrieval, and report operations.

### Database and workflow state

PostgreSQL stores portal and synthetic operational data. The pgvector extension supports vector retrieval when dense regulatory search is enabled. Alembic migrations prepare the database. Investigation events, checkpoints, report revisions, and review state support persisted workflow activity.

### AI and retrieval services

Groq is the configured language-model provider for supported generation tasks; a provider key is optional for parts of the application and must remain server-side. Regulatory retrieval can run lexically, with optional dense/hybrid retrieval when the required dependencies and model are available. Historical evidence tools are deterministic application functions and do not require an LLM call.

### Main request flow

The browser sends authenticated requests to FastAPI. The API checks the session and case scope, calls the relevant service or approved tool, and reads or writes permitted records in PostgreSQL. Where an investigation run uses a model, LangGraph coordinates the requested steps and persists progress. The UI presents the resulting evidence and draft for analyst review.

## Multi-agent investigation architecture

The investigation workflow is a **supervisor-led graph of focused agents**, implemented with LangGraph. It is not a collection of unrestricted agents that can freely call one another or access arbitrary data. The workflow selects fixed specialist branches, and all evidence access goes through the same case-scoped tool registry.

```mermaid
flowchart TD
    Start([Investigation starts]) --> Supervisor[Supervisor Agent<br/>load alert and plan branches]
    Supervisor -->|parallel fan-out| Customer[Customer Intelligence Agent]
    Supervisor -->|parallel fan-out| Transaction[Transaction Intelligence Agent]
    Supervisor -->|parallel fan-out| Compliance[Compliance Agent]
    Customer --> Verify[Evidence and Counter-Hypothesis Agent<br/>verify claims and assess alternatives]
    Transaction --> Verify
    Compliance --> Verify
    Verify --> Decision{Follow-up research needed<br/>and budget remains?}
    Decision -->|Yes: bounded rounds| Research[Update research plan]
    Research --> Customer
    Research --> Transaction
    Research --> Compliance
    Decision -->|No| Writer[Report Writer Agent<br/>assemble a reviewable draft]
    Writer --> Pause{{Pause for authorized human review}}
    Pause --> End([Resume after analyst disposition])
```

### Agent roles

| Agent | Responsibility |
| --- | --- |
| **Supervisor Agent** | Loads the authorized alert, uses its monitoring rule to select relevant investigation branches, and identifies initial information gaps. Rule-specific baseline branches are retained even when model planning is unavailable. |
| **Customer Intelligence Agent** | Retrieves scoped customer profile, KYC documents, and complaint context; proposes relevant facts and records documentation gaps. |
| **Transaction Intelligence Agent** | Calculates transaction statistics, retrieves relevant movements, compares observation and baseline periods, and inspects the bounded transaction graph. Graph connectivity is context, not proof of fraud. |
| **Compliance Agent** | Searches the regulatory corpus for relevant passages and creates citation candidates. It does not decide legal applicability. |
| **Evidence and Counter-Hypothesis Agent** | Replays candidate claims through the evidence verification tool, rejects unsupported claims, considers plausible legitimate explanations, and identifies missing information or follow-up branches. |
| **Report Writer Agent** | Orders verified evidence for the report and identifies uncertainties and missing information. It selects evidence references rather than inventing factual conclusions. |

The report may also pass through report localization when another supported report language is requested. Localization preserves the report structure and source evidence rather than changing the underlying verification results.

### Execution and trust boundaries

1. **Plan:** The supervisor reads the alert through the scoped toolkit and chooses baseline branches using the alert rule. Model planning may add branches, but cannot remove the rule-required branches.
2. **Gather:** Selected customer, transaction, and compliance branches run concurrently where applicable. Each branch has fixed tool routing and returns typed candidate facts, context, limitations, and gaps.
3. **Verify:** Candidate claims are independently checked against source records. Only verified facts are available to the report, and source references and historical availability are retained.
4. **Research again when useful:** The evidence assessment can request specialist follow-up. The graph allows bounded research rounds under configured model, tool, time, and iteration budgets. If the budget or round limit is reached, the workflow proceeds with recorded gaps and limitations.
5. **Draft and pause:** The report writer assembles verified facts, alternative explanations, uncertainties, and missing information. The graph then pauses at a checkpoint until the authenticated service authorizes a human review disposition.

The execution context binds the run to the alert, identity, historical cutoff, permitted capabilities, and limits. Tool calls validate that scope and use read-only transactions for evidence retrieval; controlled draft persistence is separately permissioned. LangGraph checkpoints and persisted events support observing and recovering runs. When a model call is unavailable, defined fallback behavior can preserve rule-based planning and evidence processing, with the limitation recorded in the run.

For graph implementation, execution budgets, recovery, and validation details, see [Phases 7–9 validation](docs/phases-7-9-validation.md), [investigation toolkit architecture](docs/investigation-toolkit-architecture.md), and [current V2 status](IMPLEMENTATION_STATUS.md).

## Data and AI

### Synthetic banking data

The default DZ-BankSim release is a fictional Algerian banking ledger with customers, accounts, institutions, merchants, and transaction attempts across January to June 2025. The repository includes generated operational data, enrichment exports, monitoring alerts, regulatory source material, and separate fictional evaluation cases. These records are simulated; no bank supplied or validated them.

The release is reproducible with the CPU-based generation pipeline and its configuration in `configs/`. Data formats, assumptions, provenance, and quality checks are documented in the dataset and enrichment guides. Evaluation cases represent varied scenarios and express reasoning expectations; they are not diagnoses or legal determinations.

### Model behavior

Model calls are used for selected investigation and regulatory answer generation. The provider is configured on the backend through environment variables. A configured model can fail or be unavailable; retrieval and deterministic evidence functions are separate from generation. Model output must be treated as a proposal and checked against referenced records and source documents.

### Historical cutoffs

Investigation retrieval uses a case cutoff. This supports point-in-time review and reduces the risk of later information appearing as if it were known earlier. The source records have different time precision; date-only records use conservative availability rules. See the historical query and retrieval methodology guides for details.

## Human review, privacy, and limitations

- **Human decision-making:** AI analysis and reports are drafts. Authorized analysts must verify facts and make review decisions.
- **Synthetic records:** The included customer and transaction data are fictional and intended for demonstration and evaluation.
- **Evidence scope:** Tools are designed to respect an investigation's authorized scope and historical cutoff. Production identity, access, audit, and institutional governance require deployment-specific review.
- **Regulatory interpretation:** Retrieved passages and generated summaries do not replace official source review or advice from qualified legal and compliance professionals.
- **Prototype status:** Some planned V2 capabilities remain incomplete. Current implementation status and known gaps are recorded in [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).
- **Credentials:** Keep `.env`, database passwords, session secrets, and provider keys private. Never put backend secrets in frontend configuration or commit them to source control.

## Run the application

### Docker Compose demo

Requirements: Docker Engine with the Compose plugin, or Docker Desktop with Linux containers enabled.

1. Create a local environment file:

```bash
cp .env.example .env
```

2. Set `POSTGRES_PASSWORD`, `DZ_DEMO_ANALYST_PASSWORD`, and `DZ_DEMO_ADMIN_PASSWORD` in `.env`. Use separate demo passwords of at least 12 characters. Add `GROQ_API_KEY` if you want model-backed features.
3. Build and start the services:

```bash
docker compose up --build
```

4. Open [http://localhost:5173](http://localhost:5173), then sign in as `analyst` or `admin` with the password configured for that account. FastAPI's Swagger interface is at [http://localhost:8000/docs](http://localhost:8000/docs).

#### Demo sign-in accounts

| Username | Password |
| --- | --- |
| `analyst` | Value of `DZ_DEMO_ANALYST_PASSWORD` in your private `.env` file |
| `admin` | Value of `DZ_DEMO_ADMIN_PASSWORD` in your private `.env` file |

These passwords are chosen when you configure the local demo; they are not shared defaults. Keep them out of this README and source control. For a deployed live demo, share the analyst password separately through a private channel.

Compose starts PostgreSQL, applies migrations, bootstraps the portal, and serves the frontend and backend. The database is kept in a Docker volume. Stop the services with `docker compose down`; this retains that volume. For the WSL hackathon tunnel walkthrough, read [DEMO.md](DEMO.md).

### Configuration notes

- `POSTGRES_PASSWORD` is required by Compose. `POSTGRES_DB` and `POSTGRES_USER` have local defaults in the Compose file.
- `DZ_DEMO_ANALYST_PASSWORD` and `DZ_DEMO_ADMIN_PASSWORD` configure local demonstration accounts.
- `GROQ_API_KEY` is optional and belongs only in the backend environment.
- `LLM_MODEL` selects the configured model; the default is `openai/gpt-oss-20b`.
- `DZ_REGULATORY_DENSE` controls optional dense regulatory retrieval. Dense mode requires its model and dependencies; lexical search is the lighter fallback.
- `VITE_API_BASE_URL` is public frontend configuration for the backend address. `CORS_ORIGINS` must allow the frontend origin when frontend and backend use separate origins.

See [.env.example](.env.example), [DEPLOYMENT.md](DEPLOYMENT.md), and [docs/development-guide.md](docs/development-guide.md) for the supported settings and deployment arrangements.

## Local development

For a native setup, install Python 3.12, Node.js 22.13 or later, npm, and PostgreSQL with pgvector. Create a database and role matching the backend configuration before applying migrations. The exact portal dependency set and migration settings are documented in the development guide and deployment documentation.

Typical development commands from the repository root:

```bash
# Backend: install the portal requirements, migrate, then start FastAPI.
python -m pip install -r backend/requirements-portal.txt
alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend python -m uvicorn app.main:app --reload --port 8000

# Frontend, in another terminal.
npm --prefix frontend ci
npm --prefix frontend run dev
```

The frontend defaults to a local API address. For a different backend URL, set `VITE_API_BASE_URL` in `frontend/.env.local` and configure the backend's `CORS_ORIGINS` to include the frontend origin. The repository also contains separate data-generation, enrichment, import, monitoring, investigation-tool, and regulatory commands; consult their guides before running a pipeline.

## Repository guide

| Path | Purpose |
| --- | --- |
| `frontend/src/` | React pages, portal workspace, components, API services, and types |
| `backend/app/api/` | System health and metadata endpoints |
| `backend/app/portal/` | Authenticated portal APIs, cases, catalog, and regulatory chat |
| `backend/app/agents/`, `backend/app/orchestration/` | Investigation specialists, planning, and LangGraph workflow |
| `backend/app/tools/`, `backend/app/repositories/` | Scoped investigation tools and data access |
| `backend/app/rag/` | Regulatory source ingestion, retrieval, and citation support |
| `backend/migrations/` | Versioned PostgreSQL schema migrations |
| `backend/tests/` | Backend unit and integration tests |
| `configs/` | Synthetic data and investigation configuration |
| `data/` | Generated synthetic records, regulatory sources, and reports |
| `evaluation/` | Offline fictional ground truth and evaluation material |
| `scripts/` | Dataset, import, monitoring, regulatory, and demo commands |
| `docs/` | Detailed architecture, methods, operations, and data documentation |
| `image/` | Prototype screenshots shown above |

## Documentation and current scope

The README introduces the system; the guides below explain individual subsystems and workflows in more detail.

- [Implementation status and known limitations](IMPLEMENTATION_STATUS.md)
- [Local development guide](docs/development-guide.md)
- [Deployment guide](DEPLOYMENT.md)
- [Hackathon demo walkthrough](DEMO.md)
- [System architecture](docs/architecture.md)
- [Synthetic dataset and generation methodology](docs/dataset-description.md) · [Data dictionary](docs/data-dictionary.md)
- [Data enrichment methodology](docs/enrichment-methodology.md) · [Enriched data dictionary](docs/enriched-data-dictionary.md)
- [Database architecture](docs/database-architecture.md) · [Import guide](docs/database-import-guide.md)
- [Monitoring rules and methodology](docs/alert-engine-architecture.md) · [Rule catalog](docs/alert-rule-catalog.md)
- [Investigation toolkit architecture](docs/investigation-toolkit-architecture.md) · [Tool catalog](docs/investigation-tool-catalog.md)
- [Regulatory retrieval architecture](docs/regulatory-rag-architecture.md) · [Source catalog](docs/regulatory-source-catalog.md)
- [Historical query guide](docs/historical-query-guide.md) · [Evidence reference format](docs/evidence-reference-format.md)
- [Access control](docs/database-access-control.md) · [Tool access control](docs/tool-access-control.md)

### Validation

The project has backend tests, frontend tests, linting, and production builds. Database-backed tests require an appropriately isolated PostgreSQL instance and the relevant environment settings. See the subsystem validation guides and [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for the latest recorded results. For example:

```bash
npm --prefix frontend run test
npm --prefix frontend run lint
npm --prefix frontend run build
```

## Team

| Contributor | Affiliation |
| --- | --- |
| Guerroudji Djmale Eddin Yasser | AI & Robotics Club, University of Saïda |
| Nasri Mohamed Amine | AI & Robotics Club, University of Saïda |

**AIpreneur Hackathon**

---

<p align="center"><strong>DZ-Investigate AI</strong><br />AIpreneur Hackathon · AI & Robotics Club · University of Saïda</p>
