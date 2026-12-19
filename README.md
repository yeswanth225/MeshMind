# MeshMind

MeshMind is a collaborative multi-device software development coordination platform. It coordinates shared project context, tasks, ownership, Git activity, local agent communication, conflict detection, validation, and review without replacing Git or creating a shared live folder.

## Application services

This repository contains:

- `apps/web`: React, TypeScript, Vite, Tailwind CSS dashboard shell.
- `apps/coordinator`: FastAPI coordinator service with SQLAlchemy/SQLite setup and `GET /api/health`.
- `apps/agent`: Node.js/TypeScript local agent for registered workspaces, Git reports, validation, and authorized local integration.
- `docs`: architecture and development notes.

## Development

Prerequisites: Node.js 24+, npm, and Python 3.11+.

```powershell
npm install
cd apps/coordinator
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..\..
npm run dev:api
npm run dev:web
```

Set `JWT_SECRET` to a random value of at least 32 characters before starting the API. Set `DATABASE_URL`, `CORS_ORIGINS`, and `VITE_API_BASE_URL` as needed. From `apps/coordinator`, run `python -m alembic upgrade head` before starting the API. Run the API and web commands in separate terminals. The web app defaults to `http://localhost:8000`. See `.env.example`.

## Verification

```powershell
npm test
npm run build
cd apps/coordinator
pytest
```

For a live Windows demo, run `./scripts/start-host.ps1` from the repository root and open [MeshMind](http://127.0.0.1:5173). The script applies migrations and starts the coordinator and frontend with a development database under ignored `.runtime/`. See [the live application demo guide](docs/live-application-demo-guide.md) for separate startup commands, agent enrollment, review integration, LAN setup, and troubleshooting. FastAPI publishes the API contract at [OpenAPI](http://127.0.0.1:8000/openapi.json).

For the two-worker LAN presentation prototype, open **Network Lab** after selecting a project. See the [Network Lab guide](docs/network-prototype-guide.md) for host and worker setup, sample images, live messaging, and distributed image batches. The [verification report](docs/network-prototype-verification.md) separates same-host results from physical LAN testing.

For the Phase 9 private-LAN setup, use `./scripts/start-host.ps1 -Lan`. It detects an active private host address, applies migrations, and checks both services before reporting their URLs. See the [multi-device setup guide](docs/multi-device-demo-guide.md) and [Phase 9 verification](docs/phase9-runtime-verification.md). The two-agent checks ran on this host; physical member-laptop connectivity remains untested.

For task acceptance, safe local validation execution, persisted review evidence, and bounded artifact transfer, see the [Phase 11 task execution guide](docs/phase11-task-execution.md) and [Phase 11 implementation audit](docs/phase11-implementation-plan.md). Phase 11 remains pending full distributed-work acceptance; see the [Phase 11 report](docs/phase11-final-report.md).

