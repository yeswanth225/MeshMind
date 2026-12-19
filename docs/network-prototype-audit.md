# Network prototype audit

## Existing components

- `apps/coordinator`: FastAPI, SQLite/SQLAlchemy, Alembic migrations through `0008`, versioned REST API, authenticated project WebSocket hub.
- `apps/agent`: independent Node.js processes, device enrollment, authenticated WebSocket connection, heartbeat, exponential reconnection, event queue, workspace registration, Git reporting. The existing stream sends agent events to the coordinator and broadcasts them to members.
- `apps/web`: Dashboard lists real projects, members and devices; Live Activity reads device/workspace/event APIs and subscribes to the project WebSocket. There is no separate Devices page; devices are on Dashboard and Live Activity. Tasks are development coordination records, not remotely executed jobs.
- `scripts/start-host.ps1` starts FastAPI and Vite; `-Lan` binds both to all interfaces and configures the browser API URL/CORS for `MESHMIND_HOST_IP`. `scripts/start-agent.ps1` requires an enrolled agent configuration. `scripts/stop-host.ps1` stops the started development services.

## Minimum prototype changes

1. Add a narrow, typed WebSocket command/reply path for test messages and an allowlisted image metadata job. Authenticate the device on every message; never accept shell commands, source file transfers, or arbitrary paths.
2. Persist messages, jobs, batches and replies in the existing SQLite database; expose host dispatch and member read endpoints. Mark work interrupted when a device disconnects.
3. Add agent handlers that acknowledge messages and inspect ten documented local PNG files inside the registered demo workspace. Report progress and file metadata only.
4. Add a Network Lab page backed by those APIs and the existing project stream. Display only registered devices and actual states, with empty slots for a four-worker presentation layout.
5. Add disposable two-agent runtime verification, LAN setup instructions, and a results report. Physical laptop testing remains separate.

The coordinator currently does not send agent commands. Existing task assignment is developer-facing and cannot be reused as a remote execution queue without changing its meaning. The demo job is therefore a small, separate record in the coordinator, while reusing the same device connection and authentication. No new service or dependency is needed.
