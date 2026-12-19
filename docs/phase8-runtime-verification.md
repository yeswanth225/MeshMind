# Phase 8 runtime verification

Date: 2026-12-19. Environment: local Windows development host, FastAPI on 127.0.0.1:8000, Vite on 127.0.0.1:5173, SQLite in ignored `.runtime/`. All Git operations below used a disposable repository under `.runtime/meshmind-phase8-*`.

## Observed workflow

Run `./scripts/start-host.ps1`, then `$env:MESHMIND_EXTERNAL_HOST='1'; node verification/phase8-runtime.mjs`. The latter uses real HTTP APIs, the Node agent, WebSocket device registration, real Git commits, and local `git merge --ff-only`.

| Step | Expected | Actual | Result |
| --- | --- | --- | --- |
| Host services | Frontend and health respond | HTTP health returned `{"status":"ok","service":"coordinator"}`; frontend responded 200 | PASS |
| Agent registration | Device connected via WebSocket | Device `575bf486-2b6e-4745-8535-ab6efc02926c` reported CONNECTED | PASS |
| Validation | Allowed task check persists | Agent exited 0; review API included `unit: PASSED` | PASS |
| Review submit | Real file and commit metadata | Review API included `demo.js`, one initial commit, and validation | PASS |
| Feedback | Developer sees host comment and decision | Review detail showed CHANGES_REQUESTED and one comment | PASS |
| Resubmission | New reviewed head | New review `d8ecaeb8-126a-49e7-b8c5-fd6482693081` submitted after second commit | PASS |
| Approval | Host decision persists | Review detail showed APPROVED at head `9cb64b1054ba799e5d5d69a398903357759f2f4e` | PASS |
| Authorization gate | Integration without approval rejected | Agent CLI exited 1 | PASS |
| Integration | Local target fast-forwards; history recorded | `main` changed from `831aa05a77c127368d5237cf49bbf73a6923fb1b` to reviewed head; one integration record | PASS |
| One-use authorization | Reuse rejected | Agent CLI exited 1 | PASS |

The agent was restarted after the automated run and API again reported CONNECTED. The live browser Live Activity page showed the device CONNECTED, stream Online, and branch main.

## Browser inspection

The browser logged in with a disposable account and displayed actual project, member, device, task, Git, validation, review, and integration records. Dashboard, Projects, Tasks, Shared Context, AI Prompt Generator, Live Activity, Conflicts, Code Reviews, Validation, and Settings rendered and navigation worked. The Code Reviews detail displayed the two real commits, `demo.js`, validation status, and the prior review feedback. Dark and light themes rendered. After a hard refresh, login and selected project persisted. Browser console errors observed: none. The demo project had no published context or contracts and no conflict records, so those pages showed empty states. Individual forms and error states on every page were not exhaustively exercised. A physical second laptop and LAN firewall access were NOT TESTED.

## Tests

- `python -m pytest -q` in `apps/coordinator`: 13 passed, 2 dependency deprecation warnings.
- `npm test` at root: 1 passed, 1 skipped. Initial sandboxed attempt failed to spawn Vitest workers (`EPERM`); rerun with process permissions completed.
- `npm run build`: passed.
- `npm --prefix apps/agent run test`: 11 passed.
- `npm --prefix apps/agent run build`: passed.

No Git repository exists at the workspace root, so no commit or branch status was available. No master project specification file was found in the workspace; the existing implementation audit and phase documentation were used. Screenshots were captured in the browser tool during verification but were not saved as workspace files.
