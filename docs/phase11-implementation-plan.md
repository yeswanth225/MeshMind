# Phase 11 implementation plan and audit

## Existing implementation audited

- The existing coordinator already had persistent `Task` and `TaskActivity` records, assignment and dependencies, authenticated device endpoints, a reconnecting WebSocket agent, validation checks, code reviews, and a fixed ten-image Network Lab demonstration.
- Task assignment previously skipped device acceptance and there was no agent task execution or completion evidence path. The Network Lab's ten fixed image metadata batches are separate from general development tasks.
- Validation commands are configured and allowlisted on the agent and restricted to a registered Git workspace. They are reusable as bounded local task work; coordinator input is never passed to a shell.
- Alembic is the database migration strategy; the Phase 10 head in the checked-in migration chain is `0012_invitation_revocation`.
- There is no `.git` directory in this workspace snapshot, so the active branch and pre-existing Git modifications could not be inspected.

## Implemented Phase 11 foundation

1. Extended task lifecycle with pending acceptance, acceptance, in-progress, review submission, approval, failure, rejection, and cancellation. Invalid agent acceptance, duplicate starts, and completion without host approval are rejected. Assignment acceptance expires after 24 hours and is returned to READY on a subsequent agent poll.
2. Added persisted agent-reported progress, acceptance and lease timestamps, failure reason, and task activity entries. Device actions are scoped to its authenticated identity, project, and assignment. Progress is explicitly labelled as agent-reported.
3. Reused the registered-workspace validation allowlist for actual local task execution through `task run <task-id> <check-id>`. A persisted passing `ValidationResult` is required to submit this execution path. Failed and timed-out checks persist their result and fail the task.
4. Added host-only input artifacts and agent output artifacts, with 5 MiB per-file bounds, SHA-256 validation, duplicate-digest prevention, task and device authorization, and artifact activity. Artifacts are stored by the coordinator in SQLite and are never written into another member's workspace. Agent commands list and retrieve inputs to a separate agent data directory and upload a task-allowed workspace file.
5. Code review submission and review decisions now pass through the task transition service and append task history. The TaskBoard displays the expanded states, reported progress, failures, activity, and downloadable artifacts.

## Required honest limitation

This is not yet the complete Phase 11 acceptance result. The current general task execution path can execute only locally registered validation checks; it does not implement a general task handler/plugin protocol, a durable background execution queue, or automatic execution of arbitrary task instructions. Progress is submitted by explicit agent actions and is not automatically sampled from meaningful work units. In-progress work is not automatically resumed after an agent restart: the persisted task stays in progress for host inspection and explicit failure/reassignment. Artifact storage is single-request JSON/base64 (5 MiB) rather than chunked streaming. The existing image demo handles ten fixed fixture images outside the task lifecycle, not 1,000 images distributed through task records. No standalone installer was built or signed. Physical multi-device acceptance was not run.

These constraints prevent claiming Phase 11 acceptance is complete. They are recorded here rather than represented as completed distributed execution.
