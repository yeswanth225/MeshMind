# Network prototype verification

Date: 2026-12-19. Environment: Windows, one FastAPI coordinator on 127.0.0.1:8000, one Vite frontend on 127.0.0.1:5173, SQLite, two independent Node.js agent processes, two disposable Git workspaces with ten real PNG files each under ignored `.runtime/`. This is same-host testing; physical Wi-Fi laptops were unavailable.

## Results

| Check | Status | Evidence |
| --- | --- | --- |
| Two agent registrations and WebSocket connections | VERIFIED | Network Lab API reported Worker Laptop 1 (`4d7afb44-487b-44e9-957e-cb5e71204d53`) and Worker Laptop 2 (`0766786c-1f37-4441-b76a-bdbc2d643b5e`) CONNECTED. |
| Test message round trip | VERIFIED | The coordinator sent a command to Worker Laptop 1; the agent replied over WebSocket; persisted response was ACKNOWLEDGED with 9 ms latency in the automated run and 8 ms in the browser run. |
| Distributed job and real image processing | VERIFIED | A ten-image job was split into two five-image batches. Both agents read local PNG headers and reported dimensions and file sizes; ten distinct results were stored. Browser action created another job, showed BUSY workers and progress, then COMPLETED with five results per worker. |
| Worker interruption | VERIFIED | Worker 2 was stopped during a batch. Its batch and parent job became INTERRUPTED and were not marked completed; Worker 1 finished its own batch. |
| Reconnection | VERIFIED | Restarting Worker 2 returned both devices to CONNECTED; a new two-worker job completed. |
| Coordinator restart recovery | VERIFIED | FastAPI and Vite were restarted while both worker processes stayed alive. The new coordinator accepted both WebSocket reconnections; Network Lab showed both CONNECTED. |
| Browser page and controls | VERIFIED | Logged into the actual web app, opened Network Lab, saw actual device and job records, clicked **Send Test Message** and **Create and distribute image job**, and observed persisted responses. No browser console errors were observed. |
| Physical LAN communication | NOT TESTED | No second physical laptop was available. The host was run in local mode. LAN startup, private firewall and worker setup are documented but physical reachability has not been verified. |
| Real remote IP display | NOT TESTED | Local agent processes run on the host. The page shows “Endpoint: unavailable” for workers. Host LAN addresses are discovered; Wi-Fi address selection is available. |

The first automated run exposed a transaction ordering defect: both batches had completed, while the parent job still showed RUNNING. `refresh_job` now flushes batch changes before calculating job status. The second run passed. The browser also displayed an INTERRUPTED historical job accurately.

## Existing suites and builds

- `python -m pytest -q` in `apps/coordinator`: **14 passed**, 2 dependency deprecation warnings.
- `npm --prefix apps/agent run test`: **12 passed**.
- `npm test`: **1 passed, 1 skipped**. The skip predates this prototype.
- `npm run build`: **passed**.
- `npm --prefix apps/agent run build`: **passed**.
- `node verification/network-prototype-runtime.mjs`: **7 checks verified** on the successful run. Its initial run failed on the parent-job status defect noted above.

## Files

Added: `docs/network-prototype-audit.md`, `docs/network-prototype-guide.md`, this report, `apps/coordinator/app/api/network_lab.py`, migration `0009_network_lab.py`, `apps/coordinator/tests/test_network_lab.py`, `apps/agent/src/demo/index.ts`, `apps/agent/src/demo.test.ts`, `apps/web/src/NetworkLab.tsx`, `demo-dataset/README.md`, ten PNG fixtures, `verification/generate-demo-images.py`, and `verification/network-prototype-runtime.mjs`.

Modified: `apps/coordinator/app/models.py`, `apps/coordinator/app/api/agent.py`, `apps/coordinator/app/main.py`, `apps/agent/src/main.ts`, `apps/agent/src/network/index.ts`, `apps/agent/src/config/index.ts`, `apps/web/src/App.tsx`, `apps/web/src/api.ts`, `apps/web/src/styles.css`, and `scripts/stop-host.ps1`.

## Limits

The job inspects PNG metadata; it does not transform images or run machine learning. It requires a fixed local dataset on each worker and sends no image bytes. An interrupted batch stays interrupted; the user starts a new job after reconnecting. The coordinator currently uses its in-process WebSocket hub, appropriate for one development coordinator process. Physical LAN and firewall rules still require on-site testing.
