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

The production application has separate backend-authorized Host and Member workspaces. Hosts invite and manage members from **Connectivity** and distribute real PNG workloads from **Task Distribution**. Members enroll their agents from **My Device**, accept their own development tasks in **My Tasks**, and see their scoped batches in **Assigned Workloads**. See the [Phase 13 connectivity guide](docs/phase13-connectivity-guide.md) and [role permissions](docs/phase13-role-permissions.md).

To connect another laptop, click **Invite Member** on the host dashboard, generate and copy a LAN invitation, and open it on the member laptop. Register/sign in, click **Join Project**, then follow the complete agent commands in **My Device**. The browser shows actual enrollment, connection and worker capacity separately. See the [current multi-device connection guide](docs/multi-device-connection-guide.md) and [verification results](docs/multi-device-connection-verification.md).

Earlier Network Lab and browser demonstrations are retained under `apps/web/src/prototypes` and their compatibility endpoints. They are excluded from production navigation. Existing [Network Lab documentation](docs/network-prototype-guide.md) describes that earlier demonstration, not the current production workspace.

For the Phase 9 private-LAN setup, use `./scripts/start-host.ps1 -Lan`. It detects an active private host address, applies migrations, and checks both services before reporting their URLs. See the [multi-device setup guide](docs/multi-device-demo-guide.md) and [Phase 9 verification](docs/phase9-runtime-verification.md). The two-agent checks ran on this host; physical member-laptop connectivity remains untested.

For task acceptance, safe local validation execution, persisted review evidence, and bounded artifact transfer, see the [Phase 11 task execution guide](docs/phase11-task-execution.md) and [Phase 11 implementation audit](docs/phase11-implementation-plan.md). Phase 11 remains pending full distributed-work acceptance; see the [Phase 11 report](docs/phase11-final-report.md).

