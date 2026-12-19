# Phase 4 shared context and API contracts

FastAPI `/openapi.json` is the coordinator API source of truth. The project contract registry exports published contracts as OpenAPI 3.1 at `GET /api/v1/projects/{project_id}/contracts/openapi`. Contract request, response, and error bodies use JSON Schema 2020-12. The project context category `DATABASE_SCHEMA` stores JSON Schema as text and is validated before creation or revision.

All routes use `/api/v1/projects/{project_id}` and require project membership. Developers can create draft context and contract proposals. The host approves, rejects, and publishes. Project members see approved and published versions; drafts and rejected versions are host-visible. Each version has its own immutable content, stable `document_id`, increasing `version`, creator and approval metadata. `is_outdated` is calculated relative to the latest published version. Approved or published content is never overwritten by revision.

## Context routes

- `GET/POST /contexts`; optional `context_type` and `published_only` filters.
- `GET /contexts/{context_id}` and `POST /contexts/{context_id}/versions`.
- `GET /contexts/{context_id}/versions`, `GET /contexts/{context_id}/compare/{other_id}`, `GET /contexts/{context_id}/impact`.
- `POST /contexts/{context_id}/approve`, `/reject`, `/publish`.
- `GET/POST /schemas` for published shared schemas and new `DATABASE_SCHEMA` drafts. Versions and approval use the context routes.

## Contract routes

- `GET/POST /contracts`, `POST /contracts/validate`, `GET /contracts/approved`, `GET /contracts/openapi`.
- `GET /contracts/{contract_id}`, `POST /contracts/{contract_id}/versions`.
- `GET /contracts/{contract_id}/versions`, `GET /contracts/{contract_id}/compare/{other_id}`, `GET /contracts/{contract_id}/impact`.
- `POST /contracts/{contract_id}/approve`, `/reject`, `/publish`.
- `PUT/GET /contracts/{contract_id}/mock` stores optional schema-validated mock response configuration for the latest published contract. Every response is labelled `MOCK_DATA`; this is configuration storage, not a backend health check.

`affected_modules` and `affected_task_ids` are explicit impact hints. The impact endpoint also finds tasks whose `target_module` matches an affected module. The coordinator does not regenerate or edit code in developer workspaces.

Run `python -m alembic upgrade head` from `apps/coordinator` before starting the updated API. Back up existing SQLite databases before migration. The master specification was not available in the workspace, so endpoint details follow the Phase 4 request and existing API convention.
