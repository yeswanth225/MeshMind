# Phase 5 prompt generator

The coordinator builds prompts from task data and the latest **published** relevant project context and API contract version for each document. It never requests private assistant-session access or calls an external LLM. Relevant documents have matching `affected_task_ids` or `affected_modules`; unscoped project-level context is included. Contracts require an explicit task or module match. The generated prompt records exact version IDs, generation time, and warnings about missing documents or newer unpublished proposals.

Endpoints under `/api/v1/tasks/{task_id}`:

- `POST /prompt/preview` builds without saving.
- `POST /generate-prompt` saves a snapshot and returns it. Identical inputs return the existing unedited snapshot unless `regenerate: true` is passed.
- `GET /prompt` returns the latest saved snapshot.
- `GET /prompt/history` and `GET /prompt/history/{snapshot_id}` retrieve immutable history.
- `POST /prompt/save` saves an explicitly edited copy with `content` and `source_snapshot_id`; the source must be the latest snapshot.

Generation and history are limited to the project host and task assignee. Preview and generation accept optional `context_document_ids` to include a subset of relevant published context. Saved snapshots contain the prompt text, input fingerprint, context and contract version IDs, warnings, actor, timestamp, and edit flag. A new snapshot is created after relevant input changes or explicit regeneration. The prompt text is deterministic for a given input and generation timestamp.

File ownership is inferred from other active assigned tasks with overlapping allowed files or the same target module; there is no separate ownership registry yet. Existing implementation information uses bounded Git report metadata only. The builder redacts common credential lines and token patterns, but source material should still be reviewed before copying to an external assistant. The editor does not silently modify approved project documents or developer-owned code.

Apply migration `0004_phase5` with `python -m alembic upgrade head` from `apps/coordinator` before using the endpoints. The master specification has not been available in this workspace, so this contract follows the Phase 5 request and the existing `/api/v1` convention.
