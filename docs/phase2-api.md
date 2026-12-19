# Phase 2 API contract

FastAPI `/openapi.json` is the authoritative request and response schema. All new endpoints use `/api/v1`; `/api/health` remains the foundation compatibility endpoint. Send `Authorization: Bearer <access_token>` on protected routes. JWT access tokens expire after one hour; logout revokes the current token. Errors use `{"error":{"code":"REQUEST_ERROR|VALIDATION_ERROR|INTERNAL_ERROR","message":"...","details":[]}}`, with `details` only for validation errors.

## Routes

- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`
- `POST /api/v1/projects`, `GET /api/v1/projects`, `GET /api/v1/projects/{project_id}`, `PATCH /api/v1/projects/{project_id}`, `DELETE /api/v1/projects/{project_id}` (archives)
- `POST /api/v1/projects/{project_id}/members`, `GET /api/v1/projects/{project_id}/members`, `PATCH /api/v1/projects/{project_id}/members/{member_id}`, `DELETE /api/v1/projects/{project_id}/members/{member_id}`
- `POST /api/v1/projects/{project_id}/invitations`, `GET /api/v1/invitations/{code}`, `POST /api/v1/invitations/join`
- `POST /api/v1/devices/register`, `GET /api/v1/devices?project_id=...`, `POST /api/v1/devices/heartbeat`, `PATCH /api/v1/devices/{device_id}`

Invitation codes are returned only at creation. The database stores their SHA-256 digests. Device status is derived from the last heartbeat and becomes offline after two minutes. No background presence is fabricated.

## Deployment notes

Run `python -m alembic upgrade head` from `apps/coordinator` before starting the API. Preserve and review the SQLite file before migrating an existing installation. Use a unique random `JWT_SECRET` in each deployment and never commit it. Set `CORS_ORIGINS` to the exact web origins.

The frontend currently uses manually declared TypeScript response shapes. Generate types from OpenAPI before expanding the contract. The invitation usage check is not safe for concurrent joins across multiple coordinator processes on SQLite; serialize redemption or move to a database with row locking before multi-process deployment.
