# OpalPOS

New OpalPOS: FastAPI backend + Next.js web back office, run with Docker.

```
backend/   Python 3.14 · FastAPI · SQLAlchemy (async) · Alembic · Celery
web/       Next.js · TypeScript · Tailwind
infra/     Server compose file + deploy script (OVH server behind Ploi's Nginx)
.github/   CI: test, build Docker images (GHCR), deploy to staging
```

## Run locally

```bash
docker compose up --build
```

| Service | URL |
| --- | --- |
| Web | http://localhost:3000 |
| API docs | http://localhost:8000/docs |
| Flower (jobs) | http://localhost:5555 |

Postgres (5432) and Redis (6379) are exposed on 127.0.0.1 only.

## Common commands

```bash
docker compose exec api pytest                                # backend tests
docker compose exec api alembic revision --autogenerate -m "…" # new migration
docker compose exec api alembic upgrade head                   # apply migrations
docker compose exec web npm run lint                           # web lint
docker compose exec api python -m app.cli create-admin --name "Admin" --email you@example.com  # SaaS admin
```

Web: shop owners use `/login` and `/dashboard`; the SaaS admin uses `/admin/login` and `/admin`.

## Server (staging)

1. Ubuntu 24.04 server connected to Ploi; install Docker.
2. Copy `infra/docker-compose.server.yml`, `infra/deploy.sh` and a filled `.env`
   (from `infra/.env.server.example`) to `/home/ploi/opalpos`.
3. Ploi sites proxy `api.<domain>` → `127.0.0.1:8000` and `app.<domain>` → `127.0.0.1:3000`.
4. Pushing to `main` runs CI, builds images and deploys with `deploy.sh`.

## API so far

| Method | Path | |
| --- | --- | --- |
| GET | `/health` | API + database check |
| POST | `/api/v1/auth/register` | New business, main branch, owner; returns tokens |
| POST | `/api/v1/auth/login` | Username, email or phone + password |
| POST | `/api/v1/auth/refresh` | Rotates the refresh token |
| POST | `/api/v1/auth/logout` | Revokes the refresh token |
| GET | `/api/v1/auth/me` | Current user |
| POST | `/api/v1/admin/auth/login` | SaaS admin login |
| GET | `/api/v1/admin/auth/me` | Current admin |
| GET | `/api/v1/admin/stats` | Platform totals and 14-day sign-ups |
| GET | `/api/v1/admin/businesses` | Search, status filter, pages |
| PATCH | `/api/v1/admin/businesses/{id}` | Suspend or activate a business |
