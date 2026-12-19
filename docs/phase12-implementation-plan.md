# MeshMind Phase 12 implementation plan

## Repository audit

### Starting state

- Repository: `E:\meshmind`, branch `main`, commit `5193322` (`Implement durable distributed image workloads`). The working tree was clean at audit time; `main` tracks `origin/main`.
- The Git repository contains the Phase 9–11.1 application. The ignored `apps/coordinator/*.db` files and `.runtime` state are local data and are not tracked.
- No standalone Windows installer exists. The supported deployment is PowerShell plus the existing Python, Node.js, and npm dependencies.

### Existing functionality to preserve and reuse

- `scripts/start-host.ps1 -Lan` launches the FastAPI coordinator and Vite frontend. `scripts/lan-host.ps1` finds an active private Ethernet/Wi-Fi IPv4 address and requires an explicit choice if multiple candidates exist. `start-coordinator.ps1` sets the API bind address and CORS origins; `start-frontend.ps1` sets the browser API base URL. `firewall-lan.ps1` offers explicit Private-profile/LocalSubnet firewall rules and does not disable the firewall.
- The browser invitation flow registers/logs in a project member and joins the invited project. Device credentials are separately registered and enrolled; joining in a browser does not itself create an agent connection.
- The agent uses a project-scoped device credential, authenticated WebSocket, persisted local event queue, heartbeat/event reporting, bounded reconnect backoff, and workspace validation. `configure`, `enroll`, `add-workspace`, `start`, `stop`, and `status` commands already exist.
- Phase 11.1 adds the SQLite/Alembic persistent workload queue, capacity profiles, `image.resize.v1` worker, lease renewal/retries, durable input/output artifacts, checksum and dimension validation, result aggregation, and a real same-host integration test that starts two agent processes.
- The web app already shows registered devices and workload worker capacity/progress from coordinator APIs. The API is HTTP/WebSocket in development; there is no TLS termination and this must not be described as encrypted transport.

### Gaps and risks found

1. There is no `setup-agent.ps1` for a clean second laptop and no `check-connection.ps1` covering coordinator health, TCP reachability, URL shape, and local agent state.
2. `start-agent.ps1` assumes MeshMind source and dependencies have already been cloned/installed and an agent JSON config already exists. The exact beginner workflow from a browser invitation to an enrolled worker is not packaged as one guided setup.
3. Host startup needed configurable frontend/API ports, complete LAN startup diagnostics, and a dedicated connectivity check; these are implemented in this phase.
4. Presence has meaningful server-side distinctions (membership, device socket status, fresh worker capacity, active assignment count), but the UI does not present a single explicit lifecycle for “member joined”, “agent configured”, “agent connected”, “worker available/busy/disconnected”. A saved local agent configuration is only knowable on that laptop; the server must not infer it from membership.
5. Agent registration is already idempotent by user/project/device name in `enroll`; explicit repeated enrollment rotates its device credential. Setup must use that existing path and avoid a second device row on rerun.
6. The existing same-host integration test covers two agents, real image processing, WebSocket registration, and coordinator restart/reconnect. It does not prove physical LAN, Wi-Fi interruption during active processing, or a 1,000-distinct-input distributed run.
7. Existing scripts and docs are developer oriented. Firewall help must remain explicit, Private-profile-only, scoped to LocalSubnet, reversible, and never silently applied.

### Architecture and security constraints

- Keep one FastAPI coordinator, one SQLite database, one web app, and independent local agents. Keep WebSocket eventing and REST workload APIs. Do not replace the persistent queue.
- The server owns membership, invitation, device and workload state. “Member joined” comes from membership; “agent connected” comes from authenticated live socket/heartbeat; “worker available/busy” comes from fresh capacity and assignment records. The UI may report local configuration only from the local agent CLI on that machine.
- Workers connect outbound to the configured host LAN coordinator address. Never configure a remote worker with `localhost` or `127.0.0.1` for a non-local host.
- Keep allowlisted handlers, bounded input/output sizes, lease ownership, retries, SHA-256 checks, and no arbitrary remote commands. Do not expose access tokens or device credentials in logs, URLs, or UI responses.
- Do not disable Windows Firewall, add Public-profile rules, create router port forwarding, or claim TLS. Explain that HTTP/WS requires a trusted private network until a TLS endpoint is deliberately configured.

## Implementation sequence

### 1. LAN configuration and diagnostics

- Review and improve existing LAN address selection and startup output without hardcoded subnets or host IPs.
- Make API and frontend ports configurable and ensure Vite binds the intended host interface; consistently derive browser REST and WebSocket API URLs from the selected/configured coordinator address.
- Add `scripts/check-connection.ps1` to show candidate host IPv4s, test chosen ports, call the coordinator health endpoint, show frontend reachability, and report local agent state without changing firewall settings.
- Add configuration/unit tests for invalid URLs, address selection, configurable ports, CORS origins, and health failures.

### 2. Second-laptop agent setup

- Add a short-lived, one-time agent enrollment code, created by an authenticated project member after browser join. Redeeming it creates/reuses that member's named device and returns the existing 30-day device credential once. Store only a hash of the short-lived code and revoke prior unused codes when issuing a new one.
- Add `scripts/setup-agent.ps1` to verify prerequisites, install the existing agent dependencies, gather/validate coordinator URL and project details, and invoke the existing configure/enrollment flow. It must not print “success” without checking real URLs/credentials and must not overwrite an existing config.
- Keep device registration idempotent and use the short-lived code instead of copying a user JWT. Persist the device credential under the user's MeshMind config directory, inheriting the Windows profile ACL. Never put secrets in command-line arguments or diagnostic output.
- Improve `start-agent.ps1` with connection preflight, connection errors, status output, and safe Ctrl+C/`stop` behavior. Preserve reconnect backoff and existing local workspace restrictions.
- Add beginner instructions with exact commands for both machines, setup examples, firewall choices, enrollment, health/status checks, and troubleshooting.

### 3. Device and worker lifecycle in the UI

- Reuse device, heartbeat, workload-capacity, assignment, and WebSocket state to show distinct joined/configured/connected/available/busy/disconnected concepts. Never show a browser member as an online worker.
- Include device name, member identity, OS/agent version, actual heartbeat time, capacity/handler support, active workload, completed/failed counts, and connection errors when those fields exist in real coordinator data.
- Add frontend tests around offline/stale devices, connected agents without capacity, available and busy workers, and refresh/reconnect states.

### 4. Cross-machine workload/recovery hardening

- Keep Phase 11.1 queue and `image.resize.v1`. Add regression tests for assignment ownership, capacity freshness, duplicate result submissions, integrity mismatch, heartbeat loss/recovery, lease recovery/retry limit, partial workloads, and restart persistence.
- Add an automated integration run that starts the real coordinator and worker processes, but label it same-host. Provide a separate disposable LAN test procedure/script for physical Windows machines; do not report LAN PASS unless two actual hosts were used.
- Add a bounded 1,000-output verification path using distinct images when available. Report input distinctness, per-worker assignments, completions, failures/retries, processing time, and verification. If the fixture set or hardware cannot support a distinct-input physical run, explicitly state so.

### 5. Regression, documentation, Git

- Run the complete coordinator, agent, and web test suites, both production builds, fresh migration and an upgrade-from-previous-migration check.
- Review the final diff, ignored runtime files, credential/token paths and staged contents. Preserve existing local ignored databases/configuration.
- Commit the finished changes on `main` and push without force only if the current remote remains a fast-forward target; do not rewrite or replace remote history.

## Acceptance and physical test boundary

Automated acceptance requires clean agent setup/config validation, a real coordinator health check, authenticated agent registration, actual live presence, worker capacity and workload execution through the existing queue, and verified result artifacts. Restart/reconnect and duplicate/retry behavior must be covered by automated tests.

Physical acceptance requires a second independent Windows laptop on the same reachable private LAN. From that machine, open the host invitation, join with a real account, install/configure and enroll the agent, observe its live status at the host, execute real images remotely, and test disconnect/reconnect and coordinator restart. If that laptop or network access is unavailable here, report physical acceptance as pending and provide exact reproducible steps rather than fabricating it.

## Implementation status

- LAN startup, configurable ports, invitation URLs, coordinator health, OpenAPI visibility, CORS, and connectivity diagnostics: implemented; host-side checks passed.
- One-time agent enrollment, member setup/start scripts, and lifecycle/workload UI: implemented and covered by automated tests where applicable.
- Coordinator, agent, and web regression; both builds; and migration upgrade: passed (see `docs/phase12-testing-results.md`).
- Physical two-laptop acceptance: pending. The browser initially displayed a workload-summary 404 because an older coordinator process was serving the port. That process was restarted; current OpenAPI exposes the route and health/CORS checks pass. The browser was not visually refreshed after restart, and physical second-laptop checks remain unverified.
