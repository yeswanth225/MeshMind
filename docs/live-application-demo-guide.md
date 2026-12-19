# Live application demo guide

## Prerequisites and startup

Install Python 3.11+, Node.js 20+, npm, and Git. From the repository root, run `npm install` and `python -m pip install -r apps/coordinator/requirements.txt`. The scripts assume `python`, `node`, and `git` are on `PATH`.

Start both host services with `./scripts/start-host.ps1`. For separate terminals, run `./scripts/start-coordinator.ps1` and `./scripts/start-frontend.ps1`. Stop with `./scripts/stop-host.ps1`. Start an enrolled local agent on its laptop with `./scripts/start-agent.ps1` after setting `MESHMIND_AGENT_CONFIG` and `MESHMIND_USER_TOKEN` in that terminal. Do not start the agent without an enrolled workspace.

Local URLs: frontend `http://127.0.0.1:5173`, health `http://127.0.0.1:8000/api/health`, OpenAPI `http://127.0.0.1:8000/openapi.json`. API routes use `/api/v1`; WebSocket streams use `/api/v1/projects/{project_id}/stream`. The coordinator script runs Alembic migrations and FastAPI. The scripts set `JWT_SECRET`, `DATABASE_URL`, `CORS_ORIGINS`, `VITE_API_BASE_URL`, `BIND_HOST`, and `BIND_PORT`. The development SQLite database and random secret are under ignored `.runtime/`. See `.env.example` for manual startup. Never copy the development secret to another machine.

## Login and project

Open the frontend and register an account, then create a project using an HTTPS Git URL. Invite a second account as developer. The dashboard reads members and devices from the coordinator. A device shows connected only while its authenticated agent communicates; offline devices retain last seen time.

For a disposable automated demo, run `$env:MESHMIND_EXTERNAL_HOST='1'; node verification/phase8-runtime.mjs` against the running host. It creates test accounts, a test project, and a Git repository under `.runtime/`. Demo host login details are written to ignored `.runtime/phase8-demo-login.json`; remove the file when finished. The automated run disconnects its agent on completion, so its device displays OFFLINE afterward.

## Review demonstration

1. Log in as host, select a test project, invite a developer, and create and assign a task with a task branch.
2. On the developer laptop, enroll an agent for a registered workspace and start it. Confirm Live Activity reports online and the device connected.
3. In a disposable Git checkout, create the task branch, edit a permitted file, commit, and run an allowlisted check with `node --experimental-strip-types apps/agent/src/cli.ts validate <check-identifier> <task-id>` from the repository root.
4. Submit with `node --experimental-strip-types apps/agent/src/cli.ts submit-review <workspace-id> <task-id>`. The agent reports real branch, commit, and changed-file metadata.
5. On Code Reviews, inspect files, commits, validation, and conflicts. Add a comment and request changes. The developer can open the same review to see feedback.
6. The developer commits a correction and resubmits. The host approves the new review, then selects **Authorize local integration**. Authorization is single use, expires in 15 minutes, and is bound to the reviewed head.
7. The developer operator runs `node --experimental-strip-types apps/agent/src/cli.ts integrate-review <workspace-id> <authorization-id> --confirm`. The agent requires a clean workspace and fast-forward ancestry, then performs local `git switch` and `git merge --ff-only`. It never pushes or force merges. Confirm the target branch SHA and integration history.

The automated workflow performs these steps in an isolated repository and verifies before and after Git SHAs. Use its external-host mode only with the disposable development database.

## LAN testing

Run `./scripts/start-host.ps1 -Lan`. It detects an active physical private IPv4 address; set `MESHMIND_HOST_IP` to a detected address only if more than one is available. The frontend binds to all interfaces and points API requests to that address; CORS allows that frontend origin, and WebSocket uses the same API base URL. On Windows Firewall, allow inbound **TCP 5173 and 8000** on the **Private** profile for trusted LAN laptops only. Keep router port forwarding disabled. From a second laptop, browse to `http://<host-private-ip>:5173` and configure its local agent `serverUrl` as `http://<host-private-ip>:8000`. Each laptop needs its own enrollment and user token. Verify actual access from the second laptop before claiming LAN success. See [the detailed multi-device guide](multi-device-demo-guide.md).

## Troubleshooting

- **Coordinator unavailable:** check the health URL, `.runtime/coordinator.stderr.log`, and `VITE_API_BASE_URL`.
- **Login fails:** confirm migrations completed and use an account in the current `.runtime/meshmind.db`.
- **Device offline:** check its agent process, token, project ID, workspace registration, and coordinator URL.
- **Review rejected:** check task assignment, branch, committed changes, and latest agent Git report.
- **Integration rejected:** check host authorization expiry, reviewed SHA, target branch ancestry, and uncommitted work. Resolve divergence manually; the agent never resets or discards changes.
- **LAN unavailable:** check host IP, private firewall rules, and whether both laptops can reach ports 5173 and 8000. Do not expose the development services publicly.
