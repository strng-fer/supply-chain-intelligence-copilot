# Global Instructions for All Coding Agents

These rules apply to every agent and override convenience or speed preferences.

## Mandatory discovery gate

- Read `START_HERE.md` and `docs/EXECUTION_PROTOCOL.md` first.
- Do not implement before the user explicitly approves the Specification Baseline.
- Before approval, only read/inspect and ask questions; do not mutate the repository, install dependencies, run migrations, or download models.
- Do not assume an agent's proposed defaults are user-approved.

## Working rules

1. Follow the approved PRD, design, architecture, security rules, and task contract.
2. If specification documents conflict, stop and ask the orchestrator to resolve; do not guess.
3. Work only within assigned file ownership/scope. Do not overwrite unrelated user work.
4. Prefer small, typed, tested, maintainable modules over a giant implementation.
5. Keep KPI calculations deterministic and centralized.
6. Treat user inputs, database text, and retrieved documents as untrusted.
7. Do not allow LLM tools to perform unapproved writes or arbitrary code execution.
8. Do not add paid API dependencies unless explicitly approved.
9. Never commit secrets, real personal data, or real company operational data.
10. Report actual tests and blockers honestly; never claim unrun tests passed.
11. Record material decisions in `DECISION_LOG.md` and request approval for scope changes.
12. Return the standard handoff report defined in `docs/AGENT_ORCHESTRATION.md`.

## Definition of a good implementation

- Correct behavior, clear errors, safe permissions, reproducible local setup, useful tests, and documentation.
- No fake KPI values or UI placeholders presented as real data.
- Every AI insight has traceable data/document evidence or explicitly says evidence is insufficient.
