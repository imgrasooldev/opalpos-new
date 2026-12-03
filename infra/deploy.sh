#!/usr/bin/env bash
# Deploy on the server: pull new images, run migrations, restart, check health.
# Used as the Ploi deploy script and by the GitHub Actions deploy job.
set -euo pipefail

cd "$(dirname "$0")"
export IMAGE_TAG="${1:-latest}"

docker compose -f docker-compose.server.yml pull
docker compose -f docker-compose.server.yml run --rm migrate
docker compose -f docker-compose.server.yml up -d --remove-orphans api worker beat flower web

for attempt in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    echo "API healthy (tag ${IMAGE_TAG})"
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 3
done

echo "API did not become healthy" >&2
docker compose -f docker-compose.server.yml logs --tail=100 api >&2
exit 1
