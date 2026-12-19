# Phase 11 task execution workflow

## Agent execution boundary

The coordinator assigns task metadata to the authenticated agent over the existing REST/WebSocket architecture. The agent refetches authoritative assignments after task update events and reconnects. The coordinator does not send a shell command or write into a member workspace.

Task states include `PENDING_ACCEPTANCE`, `ACCEPTED`, `IN_PROGRESS`, `SUBMITTED_FOR_REVIEW`, `APPROVED`, `COMPLETED`, `REJECTED`, `FAILED`, and `CANCELLED`, alongside the existing planning states. A device accepts or rejects an assignment; starting is a separate action. Only the host approves and completes submitted work. `TaskActivity` records lifecycle actions.

## Prepare and execute a bounded task

1. Register the member agent and its approved repository workspace using the existing agent setup instructions.
2. The host registers a coordinator check for the member's device and workspace at `POST /api/v1/projects/{project_id}/validation-checks`. Use an identifier such as `unit-check`, choose a `check_type`, `command_kind: npm_script`, the exact manifest `script_name`, that member's `workspace_id` and `device_id`, a timeout, and whether host confirmation is required. The coordinator returns the check record and ID. This authorizes the check for that device; it does not add a command to the member agent.
3. On that member computer, add the same check to its local allowlist. For example:

   ```powershell
   npm --prefix apps/agent run agent -- allow-validation <workspace-id> unit-check npm_script test
   ```

   The workspace must contain a `package.json` with the named script. The check identifier and workspace are also registered with the coordinator using the existing validation API. The command identifier is the only value the remote task run selects; the agent verifies it against its own local allowlist.
4. The host creates a task, assigns the user and optional device, and the agent receives `PENDING_ACCEPTANCE`.
5. On the member computer, inspect details and accept or reject:

   ```powershell
   npm --prefix apps/agent run agent -- tasks
   npm --prefix apps/agent run agent -- task accept <task-id>
   npm --prefix apps/agent run agent -- task run <task-id> unit-check
   ```

   `task run` executes the locally allowed check in the registered workspace with the existing timeout and output cap. It persists a validation result. A failed or timed-out result marks the task failed. A pass submits the task with the persisted result ID as evidence; it does not itself grant approval or mark the task completed.
6. The host reviews the submission, approves it, and completes the task using the existing review or task APIs.

Agent action endpoints are documented in FastAPI's OpenAPI document at `/openapi.json`; the main routes are `GET /api/v1/agents/tasks`, `POST /api/v1/agents/tasks/{task_id}/{accept|reject|start|progress|fail|submit}`, and `GET/POST /api/v1/agents/tasks/{task_id}/artifacts`.

## Task artifacts

- The host may attach an input file through `POST /api/v1/tasks/{task_id}/artifacts` with `direction: INPUT`.
- An assigned agent lists and downloads inputs using `task artifacts <task-id>` and `task download <task-id> <artifact-id>`. Downloads go under the agent configuration directory in `artifacts/<task-id>/input/`, outside the workspace.
- The assigned agent may upload a file that is both inside its registered workspace and listed in the task's `allowed_files` using:

  ```powershell
  npm --prefix apps/agent run agent -- task upload <task-id> <workspace-id> <relative-allowed-file>
  ```

- Files are limited to 5 MiB and validated with SHA-256. Existing downloads are not overwritten if the content differs. The coordinator stores the bounded content in SQLite. This prototype does not support chunked transfer or large datasets.

## Recovery and trust

Pending acceptance expires after 24 hours when the agent next polls. Duplicate acceptance and starting in the wrong state are rejected. A lost connection does not mark work successful. A task left `IN_PROGRESS` after a process or host failure remains for host inspection; the host can record failure and reassign after checking the member workspace. Automatic resumption is not implemented because re-running an unknown operation could duplicate side effects.

The agent-reported progress endpoint expects completed and total units. Its percentage is a coordination report from the worker and is not independently verified by the coordinator. Do not use the displayed percentage as proof that an artifact is correct; use persisted validation evidence, output checksum, and human review.

Use a disposable project for trials. The ten-image Network Lab demonstration remains a separate fixed fixture workflow and is not a 1,000-image task execution benchmark. A general worker plugin for distributing and verifying that workload remains future work.
