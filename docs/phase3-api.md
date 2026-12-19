# Phase 3 API and workflow

FastAPI `/openapi.json` is the request and response contract. All Phase 3 routes require a Phase 2 bearer token and project membership. Hosts create, edit, assign, and configure dependencies. Hosts or assignees change status; only hosts mark work completed. Project members can read tasks, activity, and Git reports.

## Endpoints

- `POST/GET /api/v1/projects/{project_id}/tasks` create/list; `assigned_to_me=true` filters the list.
- `GET/PATCH /api/v1/tasks/{task_id}` read/edit.
- `POST /api/v1/tasks/{task_id}/assign` accepts `user_id` and optional `device_id`.
- `POST /api/v1/tasks/{task_id}/status` accepts `status`; `POST /api/v1/tasks/{task_id}/complete` is host completion.
- `GET/POST /api/v1/tasks/{task_id}/dependencies`; `DELETE /api/v1/tasks/{task_id}/dependencies/{depends_on_id}`.
- `GET /api/v1/tasks/{task_id}/activity` returns recorded actor, action, details, and timestamp.
- `POST/GET /api/v1/projects/{project_id}/git-reports` accepts or lists bounded reports from a member's registered device.

Task states are BACKLOG, READY, ASSIGNED, IN_PROGRESS, BLOCKED, IN_REVIEW, VALIDATION_FAILED, and COMPLETED. The server enforces transitions. Required incomplete dependencies block readiness and later progress. Completing a dependency recalculates blocked dependents. Branch metadata defaults to `feature/task-<eight-character-id>-<title-slug>` when first assigned. This does not create or switch a Git branch.

The local-agent `gitRead` function only supports `branch`, `status`, `changed-files`, `commits`, `upstream`, `divergence`, and `remote`. It invokes fixed Git argument arrays without a shell and never accepts remote command text. The coordinator stores validated reports; it does not inspect laptop paths. The local agent does not yet register devices or upload reports automatically, so a trusted client must submit them. There is no real-time event channel; the board refreshes after its own edits and on project selection.

Run `python -m alembic upgrade head` from `apps/coordinator` before serving the new endpoints. Review and back up any existing SQLite database before migrating. The master specification was not provided, so these routes follow the user's Phase 3 endpoint suggestions and existing `/api/v1` convention.
