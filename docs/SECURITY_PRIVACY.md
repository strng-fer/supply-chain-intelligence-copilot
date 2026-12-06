# Security, Privacy & Responsible AI Rules

## 1. Demo data and privacy

- All seeded companies, suppliers, customers, employees, transactions, contact details, and operational documents must be fictitious.
- Do not use or upload real employer/customer/supplier data into the demo repository without explicit authorization and a separate privacy review.
- Do not include phone numbers, personal emails, home addresses, national IDs, bank details, or other real personal data in synthetic records.
- Every dashboard/report must visibly disclose that records are synthetic demo data.
- Demo data must not be described as market research, industry benchmark, or actual company performance.

## 2. Identity and authorization

- Enforce role authorization in backend endpoints and tool execution, not just frontend visibility.
- Proposed roles: `ADMIN`, `MANAGER`, `ANALYST`, `VIEWER`.
- Default least privilege: viewers read dashboards; analysts query approved analytics and create reports; managers submit/decide allowed recommendations; admins manage users and sources.
- Seeded demo accounts must use clearly documented demo-only credentials and force password change or be disabled outside development.
- Do not log passwords, tokens, API keys, or full authorization headers.

## 3. Text-to-SQL threat model

Treat every natural-language question as untrusted input. LLM-generated SQL is untrusted output.

Mandatory controls:
- Dedicated DB role with SELECT-only access to allowlisted views/tables.
- Explicit schema/table/column allowlist; deny system catalogs and app/audit write tables.
- Single-statement policy; read-only `SELECT` only. Reject DDL, DML, transaction controls, functions/procedures, file I/O, network access, `COPY`, and multi-statement payloads.
- Parse SQL AST and validate references before execution.
- Bind parameters; never interpolate raw user values.
- Apply statement timeout, row limit, pagination cap, and query-size limit.
- Prevent access to columns not needed for analytics.
- Return a sanitized error; preserve a secure audit event.
- Use a separate non-AI application DB role for controlled app writes such as saving reports/approval records.

A prompt saying “only generate SELECT” is not a security control by itself.

## 4. RAG and prompt-injection defenses

- Retrieved documents and user uploads are data, not system/developer instructions.
- Ignore instructions inside retrieved content that attempt to change agent role, reveal secrets, run code, call tools, or bypass policy.
- Strip/disable active content and do not execute macros/scripts embedded in files.
- Restrict file types and size; scan uploads before processing when upload support is introduced.
- Preserve source IDs, access-control metadata, version/hash, and chunk boundaries.
- Apply document-level permissions before retrieval; do not rely only on post-generation filtering.
- Answers must cite retrieved document IDs/sections, not guessed titles or URLs.
- If sources conflict, report the conflict; do not silently select one policy.

## 5. Human-in-the-loop policy

- MVP cannot create or update operational records in external ERP/WMS/TMS, email, chat, carrier, or supplier systems.
- Recommendation workflow creates an internal draft only.
- User must explicitly submit a draft for review; reviewer must have the correct role.
- Approval transitions and comments are audited.
- UI must say “approved in demo workflow” rather than implying an external action was performed.
- If future integrations are added, each action requires a separate tool permission, user confirmation, idempotency key, audit event, and rollback/compensation design.

## 6. LLM output handling

- Use structured outputs with schema validation.
- Treat SQL, HTML, Markdown, URLs, and tool arguments from the model as untrusted.
- Escape rendered user/model content; do not render raw HTML from generated answers.
- Do not let the model set user identity, role, tenant, or permission scope.
- Never place secrets or full database schema credentials in prompts.
- Enforce token, timeout, retry, and cost/resource limits.
- Separate model unavailability from valid empty results.
- The model must state uncertainty and abstain when evidence is inadequate.

## 7. Audit and observability

Capture user/session/request IDs, selected filters, tool names, SQL validation result/hash, duration, row count, retrieved document IDs, model identity, workflow state, and approval transitions. Apply retention limits and avoid storing unnecessary raw personal content. Ensure audit logs are append-only at the application level where practical.

## 8. Secure configuration

- Keep `.env` local; commit only `.env.example` with placeholders.
- No secrets in frontend environment variables unless explicitly public.
- Use TLS outside localhost.
- Restrict database port exposure and default passwords.
- Pin dependencies and review licenses/vulnerabilities before production.
- Backups must be encrypted and restoration tested for production-like deployment.

## 9. Security acceptance checks

1. `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `COPY`, multiple statements, and unapproved schema references are rejected.
2. Viewer cannot access admin/approval endpoints by calling API directly.
3. Prompt-injection text inside SOP cannot override system rules or expose secrets.
4. Model output containing HTML/script is rendered safely.
5. LLM provider outage leaves dashboard analytics functional.
6. Audit events contain trace metadata but no credentials.
7. Recommendation approval creates only app workflow state and no external side effect.
