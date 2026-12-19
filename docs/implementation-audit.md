# MeshMind implementation audit

## Scope and source

Audited the workspace as found. The referenced Master Project Specification is not present in the repository or provided as readable attachment. Phase labels below are provisional until that specification is supplied. No application schema or API behavior was changed during this audit.

## Existing architecture and reusable code

- Root npm workspace includes `apps/web` and `apps/agent`; Python coordinator lives in `apps/coordinator`. `clients/local-agent` does not exist; `apps/agent` is a package placeholder with no executable code. Reuse this boundary after deciding the canonical agent path.
- Web is a single React/Vite page in `App.tsx`, styled with Tailwind import plus custom CSS. Reuse the shell and centralized `src/api.ts` fetch wrapper, but validate API payloads before trusting them.
- Coordinator is a FastAPI app with settings, SQLAlchemy engine/session factory, startup `create_all`, and one health router. Reuse settings, `Base`, and router layout.
- README, `docs/architecture.md`, and `docs/development.md` cover only the foundation. No shared schemas or generated client exist.

## Dependencies and environment

- Declared JS dependencies: React, React DOM, Vite, TypeScript, Tailwind CSS, Vite React/Tailwind plugins, Vitest, jsdom, Testing Library; agent declares TypeScript. All web packages use `latest` and there is no package lock. `node_modules` exists but `node_modules/.bin/vitest` does not; installation is incomplete, so installed versions cannot be asserted.
- Declared Python dependencies: FastAPI, Uvicorn, pydantic-settings, SQLAlchemy, pytest, HTTPX. No virtual environment or dependency lock is present. Actual Python package versions were not verified.
- `.env.example` defines `VITE_API_BASE_URL`, `DATABASE_URL`, and `APP_ENV`. Backend reads a `.env` relative to process working directory. Web defaults to `http://localhost:8000`. No CORS middleware is configured, so separate Vite and API origins cannot normally complete the browser health request.
- The workspace is not a Git repository. There is no active branch or Git working tree to inspect. A previous `git init` attempt was denied access to `.git`.

## Current API, UI, database, and tests

- Backend route: `GET /api/health` returns an untyped dictionary `{"status":"ok","service":"coordinator"}`. FastAPI also exposes default `/openapi.json`, `/docs`, and `/redoc` unless configured otherwise. There is no `/api/v1` convention yet.
- Frontend has one page at `/`; there is no router. It displays loading, connected, and unavailable coordinator states. No projects, teams, or activity UI exists.
- Database has no mapped entities or migrations. Startup `Base.metadata.create_all()` creates any currently registered tables, but does not evolve existing schemas. `SessionLocal` is defined but has no scoped dependency or usage.
- API contract consists only of the health shape duplicated in Python and TypeScript. FastAPI OpenAPI is available at runtime but no explicit response model, exported schema, or generated frontend types exist.
- Tests: one pytest health endpoint test and one Vitest loading/connected test. No error path, database lifecycle, contract, or browser integration tests. Prior `npm run test` failed because `vitest` was not recognized. No test or build success is claimed in this audit.

## Security and correctness findings

- The `Exception` handler gives a generic 500 body, while framework validation and HTTP errors use different response structures. There is no centralized logging; unexpected exceptions may be hidden without diagnostics.
- Missing CORS configuration breaks the intended cross-origin browser connection. Any future CORS allowlist should be environment configured and narrow.
- No authentication or authorization exists; protect future project and device endpoints before exposing them to a network. The agent has no communication or command boundary implemented.
- The health endpoint reports process responsiveness only, not database connectivity. The frontend accepts any successful JSON response as a healthy coordinator.
- Relative SQLite path and relative `.env` lookup depend on launch directory. Startup `create_all` is unsuitable as a migration strategy once models exist.
- Dependency ranges and `latest` prevent reproducible installs. There is no CI gate or lockfile. The frontend test leaves a global fetch stub and does not cover failed HTTP/invalid payload behavior.
- Root README's two startup commands imply concurrent terminals but do not say so. The Python import path setup for pytest is not explicitly configured.

## Standards to establish before feature work

1. Keep FastAPI OpenAPI as the one API contract. Define Pydantic request/response models and error responses for each endpoint, export or generate a versioned schema in CI, and generate TypeScript types from it. Do not hand-maintain parallel entity interfaces.
2. Choose `/api/v1` for new feature routes and document handling of existing `/api/health` compatibility before changing it. Use a consistent error envelope with a stable code, message, and optional field details; map validation, HTTP, and unexpected errors. Add request IDs and structured server logging without logging secrets or source content.
3. Validate inputs with Pydantic and bounded fields; validate returned payloads or generated client contract on the web side. Use dependency injection for settings and a `yield` based SQLAlchemy session that closes and rolls back on failure.
4. Use UTC aware timestamps at service boundaries and ISO 8601 in API responses. Choose stable UUID identifiers before the first entity migration. Record database constraints and indexes alongside models.
5. Introduce Alembic with reviewed migrations before adding persistent entities. Replace startup schema creation with an explicit migration command; never silently mutate an existing database.
6. Pin and lock JS and Python dependencies, configure deterministic installs, and add pytest/Vitest conventions covering validation, failures, database transactions, and generated contracts. Add build and test checks in CI.

## Dependency-aware Phase 2–8 checklist (provisional)

- [ ] Phase 2 preparation: obtain and reconcile the Master Specification; repair dependency installation and Git setup; establish CORS, logging, error envelope, DI, API versioning, generated OpenAPI types, migration setup, and test commands.
- [ ] Phase 2: implement the specification's first project/team and shared context slice with authorization, models, migration, API, UI, and tests.
- [ ] Phase 3: add task assignment and dependency rules on the established project/user identifiers and permissions.
- [ ] Phase 4: add file ownership and AI prompt generation using task/context contracts, with bounded metadata transfer and reviewable output.
- [ ] Phase 5: implement the local agent's authenticated registration and explicit communication protocol; keep Git as the source of code history.
- [ ] Phase 6: ingest Git activity and expose status/events through defined REST and WebSocket contracts.
- [ ] Phase 7: detect ownership/task/Git conflicts using recorded facts, with explainable results and tests.
- [ ] Phase 8: add validation, code review coordination, hardening, end-to-end tests, and operational documentation.

The phase assignments above reflect the user request's feature list, not an unseen authoritative phase plan. Reorder after reading the specification.

## Phase 2 blockers

The missing Master Specification prevents validating entity definitions and phase boundaries. Dependency installation and Git initialization need repair. Browser health cannot work across the default development origins until CORS is configured. Database migration and API contract conventions should be resolved before feature persistence.
