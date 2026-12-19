# Multi-device joining verification

Verified on 20 December 2026. The test data was disposable. Existing project files, accounts and runtime database were preserved. The coordinator and Vite frontend were restarted using the existing host scripts and left running on the detected LAN address, API port 8000 and frontend port 5173. Windows Firewall was not changed.

## Automated checks

| Check | Actual result |
|---|---|
| Coordinator: `python -m pytest -q --tb=short` in `apps/coordinator` | PASS: 23 tests; two upstream Starlette/HTTPX/AnyIO deprecation warnings. |
| Agent: `npm test` in `apps/agent` | PASS: 16 tests, no skips. Includes a real FastAPI service, two separate Node agent processes with independent credentials and controlled repositories, invitation preview/join, one-time enrollment, later authenticated heartbeat, scoped member workspace, real PNG processing by both workers, returned ZIP, graceful offline, agent restart without duplicate enrollment, coordinator restart and event recovery. The integration check took 61.2 seconds. |
| Frontend: `npm run test` in `apps/web` | PASS: 18 tests, one existing environment-gated test skipped. Includes explicit join without automatic acceptance, enrollment instructions, expiry, HTTP consent, shell argument escaping, clipboard fallback, role navigation, sidebar and office regressions. Component fixtures are unit-test inputs, not runtime evidence. |
| Frontend: `npm run build` | PASS: TypeScript and Vite production bundle. |
| Agent: `npm run build` | PASS: TypeScript. |
| Existing host startup/migrations and `scripts/check-connection.ps1` | PASS: startup health checks, migrations, coordinator health and frontend; existing migration head unchanged. |
| PowerShell language parser and `git diff --check` | PASS. |

No database migration, dependency upgrade or new connectivity endpoint was required. Existing invitation preview adds `host_name` and `coordinator_url`; connectivity now publishes a typed OpenAPI response. See the current connection guide for these additive contract changes.

## Browser checks on the real application

1. Opened the running host in its existing authenticated browser session. Selected disposable **Phase 13 role verification** and clicked the new **Invite Member** dashboard button. It opened Connectivity, which displayed actual network addresses, coordinator health, invitations and project membership.
2. Generated a real single-use invitation and opened it in a new browser session. **Join MeshMind** showed the backend's project, inviter label, coordinator and expiry.
3. Registered a distinct member email, then verified the separate **Join Project** action was still required. Clicking it joined through the real coordinator and opened **My Device**.
4. Verified the account still had zero devices: membership did not fabricate enrollment. Entered a device name, explicitly opted into trusted-LAN development HTTP and inspected the generated setup/start commands. They used the current coordinator and project ID, no localhost address or embedded credential.
5. The Copy Invitation Link button reported “Copied” using the HTTP fallback. The in-app browser's separate clipboard reader returned empty, so actual cross-application clipboard content is **NOT VERIFIED** in this browser. The exact fallback behavior passed its unit test; physical-browser copy/paste remains part of acceptance.
6. An initial test registration using the reserved `.test` domain was correctly rejected as an invalid request; retrying with `example.com` registered successfully. This was invalid test input, not a successful registration claim.

## Physical two-laptop acceptance

The user confirmed that a second laptop is available. Browser reachability over Windows Mobile Hotspot is now user-confirmed, as recorded below. Remote agent checks remain **NOT TESTED** until those results are received and correlated with coordinator device/workload records. Same-host agents are not counted as physical laptops.

| Physical step | Result |
|---|---|
| Load frontend and health from Laptop 2 | PASS — user confirmed both hotspot URLs load; see follow-up below |
| Copy invitation on host; open on Laptop 2; register/sign in and join | NOT TESTED |
| Run source-based setup on Laptop 2, including dependency installation and Windows credential ACL | NOT TESTED |
| See remote agent heartbeat, capacity and workstation on host | NOT TESTED |
| Assign real PNG workload to the remote device and inspect verified output | NOT TESTED |
| Stop/restart remote agent; confirm offline/online and stable device ID | NOT TESTED |
| Interrupt Wi-Fi during a live workload lease | NOT TESTED |

The Windows setup script was syntax checked. Its new ACL and retry path have not been exercised on a second physical Windows laptop. There is no signed standalone agent installer. HTTP development mode remains unencrypted and restricted to a trusted private LAN. The supported coordinator uses one process because device presence lives in the existing in-memory WebSocket hub.

Follow [the connection guide](multi-device-connection-guide.md) for exact host/member operations and record remote observations here when available.

## Windows Mobile Hotspot follow-up

The host has upstream Ethernet `192.168.10.118` and an active Mobile Hotspot/Wi-Fi Direct adapter at `192.168.137.1/24`. MeshMind had advertised the upstream address. The host startup now accepts an explicit `-HostIp` on an active private adapter, including the hotspot; default automatic selection still excludes virtual adapters. An unassigned public test address was rejected. Explicit `-HostIp` also replaces stale advertised API/frontend URL environment overrides for this launch.

Restarted using `scripts/start-host.ps1 -Lan -HostIp '192.168.137.1'`. Frontend HTTP, coordinator health and CORS checks passed at the new hotspot origin. Windows Firewall and network profiles were not changed. The user then confirmed that **both** `http://192.168.137.1:5173/` and `http://192.168.137.1:8000/api/health` load on a laptop connected to the hotspot. This is a user-reported physical network reachability pass; independent remote agent enrollment, heartbeat, real workload execution and reconnect acceptance are still pending.

Use the hotspot URL on both laptops and generate new invitation links there. No application source edits are required on the member laptop. Existing Ethernet-origin host tabs are supported by the login follow-up below.

## Login CORS and stale-service correction

The login error was reproduced with the real server: health returned HTTP 200; a login preflight from the configured hotspot frontend returned 200; a preflight from this host's active Ethernet frontend returned 400. This blocked browser login even though the API port was reachable. LAN coordinator startup now permits the selected frontend plus exact origins on this host's active physical private addresses and configured frontend port. It does not reflect arbitrary request origins or use a wildcard.

A restart exposed an additional operational defect: `services.json` referenced failed replacement wrappers while older MeshMind wrappers still owned ports 8000 and 5173. New launches could report the old server as healthy and replace service state/logs. Startup now refuses occupied ports before replacing that state; shutdown recovers only wrappers referencing this repository's exact service scripts. The verified older MeshMind processes were stopped and the corrected services started with the existing database and accounts preserved. Firewall settings were unchanged.

Actual verification after the correction:

- All PowerShell scripts parsed successfully.
- Login preflight: hotspot frontend **200**, host Ethernet frontend **200**.
- Untrusted external origin and incorrect frontend port: **400**, without an allow-origin header.
- Created a disposable account; actual login and authenticated `/auth/me` returned **200/200** with the exact expected allow-origin header for both host origins. Test tokens were logged out/inactivated. Credentials were neither printed nor saved.
- Attempted a duplicate host launch: rejected the occupied port and preserved the existing `services.json` hash.
- Final browser login interaction in this chat: **NOT TESTED** because local browser control was unavailable. API checks above used the actual running coordinator, not component fixtures. The user should retry Continue, or hard-refresh their existing app page.

The earlier full backend/agent/frontend suite results above remain the last full-suite run; this operational correction changed only startup/shutdown scripts and documentation and was verified through the targeted live checks listed here.
