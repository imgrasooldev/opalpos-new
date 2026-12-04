#!/usr/bin/env bash
# Deploy on the server (run by GitHub Actions, or by hand from /opt/opalpos):
#   ./deploy.sh            pull the newest images, migrate, restart, check health; go back if unhealthy
#   ./deploy.sh rollback   run the images from before the last deploy again
# Database migrations are not undone by a rollback, so every migration must work with the previous code too.
set -euo pipefail

cd "$(dirname "$0")"
COMPOSE=(docker compose -f docker-compose.server.yml)
SERVICES=(api worker beat flower web caddy)
# Read one value from .env (not sourced: values like "OpalPOS <no-reply@...>" are not shell-safe).
env_get() { grep -E "^$1=" .env | tail -1 | cut -d= -f2-; }
GHCR_OWNER=$(env_get GHCR_OWNER)
API_IMAGE="ghcr.io/${GHCR_OWNER}/opalpos-api"
WEB_IMAGE="ghcr.io/${GHCR_OWNER}/opalpos-web"

log() { echo "$(date -u +%FT%TZ) $*" | tee -a releases.log; }

healthy() {
  for _ in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8000/health >/dev/null && curl -fsS -o /dev/null http://127.0.0.1:3000/; then
      return 0
    fi
    sleep 3
  done
  return 1
}

# Image ID a service runs now (empty when it is not running).
running_image() {
  local id
  id=$("${COMPOSE[@]}" ps -q "$1" 2>/dev/null | head -1)
  if [ -n "$id" ]; then docker inspect --format '{{.Image}}' "$id"; fi
}

image_id() { docker image inspect -f '{{.Id}}' "$1"; }

up() {
  "${COMPOSE[@]}" up -d --remove-orphans "${SERVICES[@]}"
  "${COMPOSE[@]}" exec -T caddy caddy reload --config /etc/caddy/Caddyfile >/dev/null 2>&1 || true
}

rollback() {
  export IMAGE_TAG=previous
  if ! docker image inspect "$API_IMAGE:previous" "$WEB_IMAGE:previous" >/dev/null 2>&1; then
    log "rollback: no previous release on this server"
    exit 1
  fi
  up
  if healthy; then
    log "rolled back to previous release"
  else
    log "rollback is unhealthy too"
    exit 1
  fi
}

deploy() {
  local old_api old_web
  old_api=$(running_image api)
  old_web=$(running_image web)

  export IMAGE_TAG=latest
  "${COMPOSE[@]}" pull --quiet api web
  # Keep what ran before as :previous, unless it is the same image.
  if [ -n "$old_api" ] && [ "$old_api" != "$(image_id "$API_IMAGE:latest")" ]; then
    docker tag "$old_api" "$API_IMAGE:previous"
  fi
  if [ -n "$old_web" ] && [ "$old_web" != "$(image_id "$WEB_IMAGE:latest")" ]; then
    docker tag "$old_web" "$WEB_IMAGE:previous"
  fi

  "${COMPOSE[@]}" run --rm migrate
  up

  if healthy; then
    log "deployed api=$(image_id "$API_IMAGE:latest" | cut -c8-19) web=$(image_id "$WEB_IMAGE:latest" | cut -c8-19)"
    docker image prune -f >/dev/null
  else
    log "new release is unhealthy, going back"
    "${COMPOSE[@]}" logs --tail=80 api web >&2 || true
    rollback
    exit 1
  fi
}

case "${1:-deploy}" in
  deploy) deploy ;;
  rollback) rollback ;;
  *)
    echo "usage: $0 [deploy|rollback]" >&2
    exit 2
    ;;
esac
