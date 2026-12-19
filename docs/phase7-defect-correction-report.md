# Phase 7 defect correction report

## Scope and repository state

The current directory `E:\meshmind` is **not inside a Git repository** (`git status --short --branch` returned “not a git repository”). No repository was initialized, reset, cleaned, committed, or pushed. Work stayed within Phase 7. The original [runtime report](phase7-runtime-verification.md), [Phase 7 workflow](phase7-conflicts-validation.md), harness, coordinator, agent, web code, models, migrations, and tests were inspected before edits. The unchanged runtime harness reproduced all four reported defects before correction.

## Corrections and confirmed root causes

| Defect | Confirmed root cause | Correction | Regression coverage |
|---|---|---|---|
| Missing OpenAPI inventory had no state | `ApiContractValidator.check` skipped a published contract when no endpoint matched; the analyzer flattened available endpoints and lost whether an inventory was missing or empty. | Added a per-contract verification response with `UNVERIFIED`, `FAILED`, or static `PASSED`, reason and issues. Missing/empty inventory stays `UNVERIFIED`; invalid JSON Schema is rejected with 422; mismatches are `FAILED`. The Conflicts UI displays the explicit status and explanation. | Unit checks for matching, mismatch, missing, empty, and invalid; live API harness repeats all five. |
| Old overlap remained active after clean reports | `ConflictReportService.sync` updated current findings but never reconciled records absent from a new analysis. | Reconcile only `FILE_OVERLAP` records when every originally involved device supplies a fresh report for the same branch after detection, and every report is clean for the path. Record the resolution reason and every status transition. One dirty, missing, or stale report retains the conflict and records why. New edit events reopen a resolved overlap. | Backend lifecycle test for one clean report, one dirty report, stale report, two fresh clean reports, and reopening; live two-agent harness confirms resolution and reopening. |
| Events API returned 500 after merge check | The read endpoint reconstructed every stored row with `EventEnvelope`, whose event type literal excluded `git.merge-check`. That request-ingest schema also carried validation intended for device-submitted events. | Added a stored-event response schema including coordinator REST metadata event types; retained the existing ingest schema and its restrictions. `GET /events` returns nested metadata. | API regression posts a merge-check event and reads it back; live harness verifies HTTP 200, `git.merge-check`, conflict evidence, and unchanged Git status. |
| CLI returned zero for failed and timed-out validation | The CLI awaited result persistence, printed the status, and returned normally; the entrypoint assigned a failure code only when an exception escaped. | After the result is persisted, set `process.exitCode` from its final status: 0 for `PASSED`, 1 for `FAILED`/`ERROR`/`CANCELLED`, 124 for `TIMED_OUT`. Keep JSON output and a short stderr status. | Isolated CLI process test checks all outcomes and persisted statuses; live harness checks exit codes alongside coordinator results. |

The new `reason` column on conflict status history is added by migration `0007_phase7_corrections`. The previous `0006_phase7` migration references the current table model, so a fresh database may already have the column; the new migration checks for it before adding. The runtime harness exercised `python -m alembic upgrade head` on a new temporary database successfully. Existing Phase 7 databases can receive the missing column without replacing their records.

## Runtime verification

Command: `node verification/phase7-runtime.mjs` from `E:\meshmind`. The final run exited **0**, with every harness result **PASS**. It used a temporary SQLite database, live FastAPI and Vite servers, two independent Node agents, and two disposable Git repositories. No production workspace or branch was modified.

| Scenario | Actual result |
|---|---|
| Two registered agents change `shared.txt` concurrently | HIGH `FILE_OVERLAP` recorded with two member IDs, two device IDs, event IDs, and reported branches. |
| Published contract without inventory | `UNVERIFIED`, reason: “No implementation OpenAPI inventory has been reported.” |
| Empty inventory | `UNVERIFIED`, reason: “The reported implementation inventory is empty.” |
| Invalid inventory | HTTP 422 `VALIDATION_ERROR`. |
| Matching inventory | Static `PASSED` in contract verification response. This does not certify runtime endpoint behavior. |
| Mismatching inventory | `FAILED` with `request_schema: type of name`. |
| Allowed validations | `PASSED`/exit 0, `FAILED`/exit 1, `TIMED_OUT`/exit 124, all persisted. |
| Unknown check | Rejected with exit 1 before execution. |
| Non-destructive merge check | Conflict finding recorded; working-tree status unchanged; `GET /events` returned HTTP 200 with `git.merge-check` metadata. |
| Both workspaces become clean | Overlap became `RESOLVED`; history includes the fresh-report reason. |
| New concurrent edits | The same historical conflict reopened as `OPEN` with a new history entry. |
| Web component against real API | Live API Vitest test passed; it displayed `UNVERIFIED` and the conflict, changed its status, and observed the new status after remount. |

## Automated checks and builds

| Command | Actual result |
|---|---|
| `cd apps/coordinator && python -m pytest -q` | 12 passed, 2 dependency deprecation warnings. |
| `cd apps/agent && npm run test` | 10 passed. Includes the existing non-destructive Git merge test and local allowlist security test. |
| `cd apps/agent && npm run build` | Passed (`tsc --noEmit`). |
| `cd apps/web && npm run test` | 1 passed, 1 live API test skipped when runtime credentials are absent. That test passed when run by the live harness. |
| `cd apps/web && npm run build` | Passed (`tsc -b && vite build`). |
| `node verification/phase7-runtime.mjs` | Final run exited 0; all recorded scenarios passed. |

## Browser verification

**NOT TESTED in a real browser.** In the previous runtime check, both the in-app browser and local Chrome timed out connecting to the harness's `127.0.0.1` port, while the harness and its child processes received HTTP 200 from the same Vite and coordinator servers. A separate process launched outside the harness also timed out. This points to tool/process loopback isolation; it is not evidence of an application routing error. The live React component test verifies API-backed rendering and persistence after remount, but does not substitute for login, dashboard navigation, console/network inspection, or a hard refresh in a browser.

## Files modified or created

- Modified: `apps/coordinator/app/models.py`, `apps/coordinator/app/agent_schemas.py`, `apps/coordinator/app/api/agent.py`, `apps/coordinator/app/api/conflicts.py`, `apps/coordinator/app/conflict_engine.py`.
- Created: `apps/coordinator/migrations/versions/0007_phase7_corrections.py`, `apps/coordinator/tests/test_phase7_regressions.py`.
- Modified: `apps/agent/src/cli/index.ts`, `apps/web/src/api.ts`, `apps/web/src/Conflicts.tsx`, `apps/web/src/Conflicts.runtime.test.tsx`, `verification/phase7-runtime.mjs`, `docs/phase7-conflicts-validation.md`, `docs/phase7-runtime-verification.md`.
- Created: `apps/agent/src/validation-cli.test.ts`, `docs/phase7-defect-correction-report.md`.

## Remaining limits

Contract `PASSED` is a comparison of reported OpenAPI schema summaries, not a runtime contract test or proof of implementation behavior. The overlap lifecycle requires fresh reports from all originally involved devices on their original branches; incomplete evidence deliberately keeps a conflict active. Real browser verification is pending an environment where the browser can reach the locally started services. No Phase 8 work was performed.
