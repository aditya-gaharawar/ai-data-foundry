#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "${APP_ENV:-}" in
  staging|production) ;;
  *) echo "Set APP_ENV to staging or production" >&2; exit 1 ;;
esac
[[ "${FOUNDRY_ENV_FILE:-}" == /* && -r "$FOUNDRY_ENV_FILE" ]] || exit 1
if [[ "${1:-}" != build ]]; then
  [[ "$(grep -E '^APP_ENV=' "$FOUNDRY_ENV_FILE")" == "APP_ENV=$APP_ENV" ]] || {
    echo "Private file APP_ENV must match the selected environment" >&2
    exit 1
  }
fi
export RELEASE_SHA
RELEASE_SHA="$(git rev-parse HEAD)"
compose=(docker compose --env-file /dev/null -f infra/compose.hosted.yml)
"${compose[@]}" config --quiet
case "${1:-}" in
  build)
    [[ -z "$(git status --porcelain)" ]] || { echo "Build from a clean checkout"; exit 1; }
    "${compose[@]}" build api web
    ;;
  check|owner) "${compose[@]}" run --rm --no-deps admin python scripts/hosted_admin.py "$1" ;;
  migrate)
    "${compose[@]}" run --rm --no-deps admin alembic upgrade head
    "${compose[@]}" run --rm --no-deps admin alembic check
    ;;
  validate)
    [[ -z "$(git status --porcelain)" ]] || { echo "Validate from a clean checkout"; exit 1; }
    for service in api worker web; do
      image=foundry-api
      if [[ "$service" == web ]]; then image=foundry-web; fi
      container="$("${compose[@]}" ps -q "$service")"
      expected="$(docker image inspect --format '{{.Id}}' "$image:$RELEASE_SHA")"
      actual="$(docker inspect --format '{{.State.Running}} {{.Image}}' "$container")"
      [[ "$actual" == "true $expected" ]] || { echo "$service release mismatch"; exit 1; }
    done
    "${compose[@]}" exec -T api python scripts/hosted_admin.py check
    "${compose[@]}" exec -T worker python scripts/hosted_admin.py worker
    "${compose[@]}" exec -T api alembic current --check-heads
    python3 scripts/validate_release.py "http://127.0.0.1:${WEB_PORT:-3000}"
    [[ "${FOUNDRY_HTTPS_ORIGIN:-}" == https://* ]] || { echo "Set FOUNDRY_HTTPS_ORIGIN"; exit 1; }
    "${compose[@]}" exec -T api python -c '
from foundry.config import settings
import sys
if settings().app_env != sys.argv[1] or sys.argv[2] not in settings().origins:
    raise SystemExit("Environment or origin mismatch")
' "$APP_ENV" "$FOUNDRY_HTTPS_ORIGIN"
    python3 scripts/validate_release.py "$FOUNDRY_HTTPS_ORIGIN"
    echo "Validated $APP_ENV at $RELEASE_SHA"
    ;;
  start)
    "${compose[@]}" run --rm --no-deps admin python scripts/hosted_admin.py check
    "${compose[@]}" up --no-build -d --wait --wait-timeout 180 api worker web
    curl --max-time 10 --fail --silent --show-error "http://127.0.0.1:${WEB_PORT:-3000}/api/v1/health/ready"
    ;;
  *) echo "Expected build, check, migrate, owner, start or validate" >&2; exit 1 ;;
esac
