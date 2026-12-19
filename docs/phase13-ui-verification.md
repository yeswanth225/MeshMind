# Phase 13 role-workspace verification

## Actual automated results

| Command | Actual result |
| --- | --- |
| `python -m pytest -q --tb=short` in apps/coordinator | 23 passed; 2 existing dependency deprecation warnings |
| `npm run test` in apps/web | 13 passed, 1 existing skipped; 4 files passed, 1 skipped |
| `npm run build` in apps/web | Passed TypeScript + Vite; 29 production modules |
| `npm test` in apps/agent, independent final run | 16 passed, 0 failed, 0 skipped |
| `npm run build` in apps/agent | Passed TypeScript check |

One parallel final agent run failed its temporary coordinator health-start wait under load (15 passed, 1 failed). The independent rerun passed all 16 in about 26 seconds; no agent test or timeout was weakened. This remains a test-harness timing limitation. An initial new-test build also rejected an unsupported Testing Library `exact` option; it was removed and the production build passed. Backend tests caught an aware/naive datetime comparison in invitation usage synchronization, which was corrected before the passing runs.

Backend coverage includes existing real agent credentials, presence, task acceptance/rejection/progress/evidence submission/approval, invitation/enrollment expiry/replay, distributed lease/retry/output verification and result aggregation, reviews, conflicts, contexts and prompts. New direct-request tests cover member scope/denials, artifact isolation, scoped notifications, invitation revocation, member task evidence, worker selection and project scheduling boundaries.

The agent integration launches an actual isolated coordinator and two independent agent processes, resizes real PNG fixtures, verifies both workers contribute, checks file events, and exercises reconnect/restart recovery. Other tests exercise controlled Git repositories, validation pass/fail/timeout/allowlist rejection and authorized fast-forward review integration. These temporary repositories are separate from the user's important repositories.

## Live browser verification

The running app at `http://192.168.10.118:5173/` was inspected with the in-app browser and actual coordinator requests. No mocked API data was injected.

1. Existing authenticated host loaded the Host navigation and dashboard; actual registered-device/workload counts were zero for the selected original project. The supplied pixel room, separate furniture, characters behind chairs and selection panel rendered. Empty bays were explicitly OPEN, not connected devices.
2. Connectivity showed detected IPv4 adapter candidates, actual API port 8000, frontend address, health `ok`, invitation history and host-only member controls.
3. Created a disposable **Phase 13 role verification** project from Host Settings.
4. Generated a real single-use invitation from Connectivity, opened it in a separate browser tab/session, and registered a distinct test member. The invitation was redeemed by the coordinator.
5. The member received the seven personal navigation pages, with no Connectivity, invitation-generation, global device management or host role selector.
6. Host created **Verify member task acceptance** and assigned it to that member. My Tasks showed PENDING_ACCEPTANCE. The member clicked Accept assignment; the persisted task became ACCEPTED and the Start task control appeared.
7. Host pages Dashboard, Live Monitoring, Devices, Connectivity, Task Management, Task Distribution, Files & Artifacts, Activity History and Host Settings rendered against the running backend. Member pages My Dashboard, My Device, My Tasks, Assigned Workloads, My Artifacts, My Activity and Account Settings rendered. No page alert appeared in the navigation checks.
8. Refreshed the member tab: its authenticated personal workspace and assigned-task count returned. Both tabs had no captured browser console errors in this verification window.
9. Host and member tabs were left open. No fake device, CPU or memory readings were inserted; unreported CPU utilization is explicitly unavailable.

Screenshots of the actual Host dashboard were displayed during verification. They were not saved as repository artifacts. The live browser demonstration covers joining and task acceptance; code-review decisions, full workload execution/output submission, rejection, device revocation and access-denial cases are covered by the automated coordinator/agent tests rather than claimed as manually repeated in the browser.

## Limits / NOT TESTED

- No physical second laptop, firewall traversal, Wi-Fi interruption or public hosting test.
- No current real worker was enrolled into the live browser test project; zero live devices is accurate. Independent real worker processes were exercised in the isolated integration suite.
- Exhaustive responsive/mobile, keyboard/screen-reader, theme contrast and motion-frame verification were not performed. Reduced-motion handling remains implemented.
- The system supports bounded `image.resize.v1` PNG work and development coordination; arbitrary distributed computation, unbounded artifact storage and multi-process coordinator deployment are not implemented.

Earlier visual-transformation records are retained in `docs/archive/phase13-visual-verification.md` and the pixel-office reference documents. This file is the current role-cleanup verification record.
