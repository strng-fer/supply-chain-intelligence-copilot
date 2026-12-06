# Agent Orchestration & Modular Work Plan

## 1. Operating model

Use one **Orchestrator Agent** as the owner of the end-to-end delivery. Specialist subagents receive narrow, independently testable tasks. Orchestrator remains responsible for product alignment, interface consistency, integration, security review, and final acceptance.

The orchestrator must not delegate implementation until `SPECIFICATION_LOCKED = true` under `docs/EXECUTION_PROTOCOL.md`.

## 2. Agent roster

| Agent | Main responsibility | Must not do |
|---|---|---|
| Orchestrator | Discovery, planning, task assignment, integration, final review | Skip approval gate or silently change scope |
| Product Analyst | Requirements, user stories, KPI acceptance criteria | Implement application code |
| Solution Architect | Architecture, contracts, schema/API decisions | Change frozen contracts without approval |
| Data Engineer | Synthetic data, schema, seed/load, analytics views | Change KPI definitions without approval |
| Backend Engineer | API, domain services, auth/RBAC, approvals | Add unrestricted AI/database access |
| AI Engineer | RAG, Text-to-SQL policy, LangGraph workflow, evaluation | Execute write operations or invent evidence |
| Frontend Engineer | UI shell, dashboards, chat/evidence, approvals UX | Hard-code production KPI values |
| QA Engineer | Test plan, test automation, regression/security tests | Mark tests passed without execution |
| DevOps Engineer | Compose, env config, health checks, deployment docs | Expose secrets or deploy without approval |
| Documentation Engineer | Setup guide, API docs, user guide, demo script | Claim unverified capabilities |

## 3. Dependency graph

```text
M0 Discovery & specification lock
        ↓
M1 Architecture + interface contracts
        ├───────────────┬────────────────┬────────────────┐
        ↓               ↓                ↓                ↓
M2 Synthetic data   M3 Backend API    M4 RAG/AI base   M5 UI foundation
        │               │                │                │
        └───────────────┴────────┬───────┴────────────────┘
                                ↓
                   M6 Copilot + analytics integration
                                ↓
                   M7 Reports + approval workflow
                                ↓
                   M8 E2E QA + security hardening
                                ↓
                   M9 Deployment + docs + handover
```

M2, M3, M4, and M5 may run in parallel only after the required contracts are frozen. M6 requires stable data/API and AI tool interfaces. M7 depends on analytics and recommendation contracts. M8 and M9 should validate the integrated application, not isolated mocks only.

## 4. Modular task breakdown

| Module | Owner | Scope | Dependencies | Deliverables / Definition of Done |
|---|---|---|---|---|
| M0 Discovery | Orchestrator + Product Analyst | Collect decisions; repository inspection; baseline | None | Approved `SPECIFICATION_BASELINE.md`; zero material open decisions |
| M1 Architecture & contracts | Solution Architect | Architecture, database schema, API schemas, AI state, UI tokens | M0 | Contract docs reviewed and frozen; no ambiguous ownership |
| M2 Synthetic data | Data Engineer | Generator, CSVs, validator, load/seed, analytics views | M1 | Deterministic dataset; FK/integrity checks pass; edge cases present |
| M3 Backend foundation | Backend Engineer | FastAPI app, auth/RBAC, config, DB session, common errors | M1 | Health/auth/API skeleton tested; role checks server-side |
| M4 RAG foundation | AI Engineer | Markdown ingestion, chunking, embeddings, retrieval, citations | M1 | Seed SOPs indexed; retrieval test and citation references pass |
| M5 Frontend foundation | Frontend Engineer | App shell, navigation, global filters, design system, responsive states | M1 | Route shell renders, components typed, filters shared consistently |
| M6 Analytics + Copilot | AI Engineer + Backend Engineer | KPI tools, safe SQL, intent router, LangGraph hybrid flow, evidence | M2, M3, M4 | Analytics/RAG/hybrid questions answer with provenance; unsafe SQL blocked |
| M7 Operational workflows | Backend + Frontend + Documentation | Inventory/logistics/procurement pages, reports, recommendation drafts, approvals | M2, M3, M5, M6 | Full journey passes; no external write action |
| M8 QA & security | QA Engineer + all owners | Unit/integration/E2E, prompt injection, SQL policy, RBAC, regressions | M2–M7 | Acceptance checklist passes or known blockers documented |
| M9 Deployment & handover | DevOps + Documentation | Compose, setup, env example, runbook, demo scenarios | M8 | Clean setup verified; no secret committed; clear limitations |

## 5. Parallelization rules

- Parallelize only modules with stable, published contracts.
- A single file or shared contract has one owner at a time.
- Frontend may use contract-backed mocks while backend is under construction, but mocks must be removed/replaced and E2E-tested before completion.
- Data Engineer owns migrations/schema and analytics views. Backend Engineer consumes schema; any schema change is a proposal to the architect/orchestrator.
- AI Engineer does not alter domain table definitions. It consumes approved analytics views and knowledge APIs.
- Frontend Engineer does not define business KPI calculations; those belong to analytics/backend.
- QA Engineer can create tests alongside modules but reports integration results only after running against the integrated app.
- Orchestrator integrates changes in small batches and reviews diffs after every handoff.

## 6. Subagent task contract

Each task assigned to a subagent must include:

```markdown
## Task ID and name
Owner:
Objective:
Specification references:
Allowed files/directories:
Forbidden files/directories:
Inputs / preconditions:
Required interfaces:
Implementation boundaries:
Acceptance criteria:
Tests to run:
Expected handoff:
Dependencies / blockers:
```

The subagent must return:

```markdown
## Handoff report
Task ID:
Status: DONE | PARTIAL | BLOCKED
Summary:
Files created/changed:
Interfaces implemented:
Commands/tests executed:
Test results (include counts and failures):
Tests not run and why:
Known limitations:
Decisions made:
Potential conflicts:
Next handoff / integration notes:
```

## 7. Shared artifacts and ownership

| Artifact | Owner | Reviewers |
|---|---|---|
| `SPECIFICATION_BASELINE.md` | Orchestrator | User, Product Analyst |
| `IMPLEMENTATION_PLAN.md` | Orchestrator | Architect, all agents |
| DB schema and migrations | Data Engineer | Architect, Backend, QA |
| API contracts | Solution Architect | Backend, Frontend, AI |
| KPI definitions/views | Data Engineer | Product Analyst, Backend, QA |
| Agent graph/state/prompts | AI Engineer | Architect, QA |
| Design tokens/component contract | Frontend Engineer | Product Analyst, Architect |
| Security policy | Architect + AI Engineer | QA, Backend |
| Acceptance results | QA Engineer | Orchestrator |
| Setup/deploy guide | DevOps + Documentation | Orchestrator |

## 8. Integration checkpoints

- **Checkpoint A:** baseline approved; no implementation started before this.
- **Checkpoint B:** database/API/AI/UI contracts frozen.
- **Checkpoint C:** synthetic data + backend endpoints + frontend shell work independently.
- **Checkpoint D:** dashboard connects to live synthetic DB; no hard-coded KPI remains.
- **Checkpoint E:** RAG, Text-to-SQL, and hybrid Copilot use real tool evidence.
- **Checkpoint F:** approval and report workflows pass from UI to backend.
- **Checkpoint G:** security and E2E suite passes.
- **Checkpoint H:** clean environment setup and handover completed.

## 9. Conflict resolution

If two agents disagree on a contract, stop parallel implementation for the affected interface. Architect proposes options with migration impact; orchestrator resolves against the approved baseline. If decision changes product behavior or scope materially, ask the user and re-lock the baseline.

## 10. Completion criteria

A module is not complete because files exist. It is complete only when its interface is implemented, tests are run, acceptance criteria are satisfied, code is reviewed, and handoff is accepted by the orchestrator.
