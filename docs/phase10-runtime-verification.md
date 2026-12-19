# Phase 10 runtime verification

Status: implementation and same-host checks completed; physical cross-device test is NOT TESTED in this environment. The Phase 9 reports document same-host two-agent verification, not physical laptop connectivity.

## Evidence from current environment

- LAN host private-IP detection returned `192.168.10.118` on the active Ethernet adapter.
- FastAPI and Vite have been started in LAN mode previously; same-host private-IP HTTP health/frontend checks returned 200. This does not demonstrate access from another laptop.
- Phase 9 two-agent automation used two independent agent processes and repositories on the host; agent tests include separate processes and reconnect.
- Backend tests cover invitation preview, add/join, single use, status, and revocation. Frontend TypeScript/Vite build passes. Host invitation UI was not browser-click tested in this run.
- Windows Firewall rules are documented in a reversible script but have not been installed or tested.

## Verification matrix

| Scenario | Expected | Result |
| --- | --- | --- |
| Invite preview, join, single-use and revoke | Reuse/revoked/expired code rejected | Backend test passed with new assertions. |
| Authenticated member joins | Membership is persisted only after login | API test passed. Frontend invitation view built; browser form NOT TESTED. |
| Agent enrollment and invalid credential | Device credential owner/project scoped; unauthorized calls rejected | Backend suite 15 passed; agent suite 12 passed. |
| Live heartbeat and offline state | Authenticated socket and heartbeat determine presence | Same-host Phase 9 runtime passed heartbeat/disconnect/reconnect. |
| Assignment and file activity | Per-device tasks delivered; file metadata associated | Same-host runtime passed real task assignment and both-agent file events. Agent does not execute arbitrary task code. |
| LAN from physical second machine | Member browser and agent reach host | NOT TESTED: no second physical laptop was available |
| Coordinator IP change | Restart host, new API and WebSocket URL used | Startup detects current interface; physical IP-change test NOT TESTED |
| Windows Firewall | Private profile LocalSubnet access only; reversible removal | NOT TESTED; administrator action was not run |

## Test and build results

- Coordinator: `python -m pytest -q --tb=short` — **15 passed**, 2 third-party deprecation warnings.
- Frontend: `npm test` — **1 passed, 1 skipped** (existing skip).
- Agent: `npm --prefix apps/agent run test` — **12 passed**.
- Frontend production build: `npm run build` — passed.
- Agent type check: `npm --prefix apps/agent run build` — passed.
- Migrations: `python -m alembic upgrade head`; current revision `0012_invitation_revocation`.
- Same-host multi-agent: `node verification/phase9-runtime.mjs` — passed independent enrollment, workspaces, persisted heartbeats, two task assignments, real file events, HIGH overlap evidence, offline, and reconnect.
- Physical LAN, host-IP change, firewall install, and browser-console tests: **NOT TESTED**.
