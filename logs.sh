#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="$SCRIPT_DIR/.deploy.env"

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "Missing local deployment config: $CONFIG_FILE" >&2
  echo "Copy .deploy.env.example to .deploy.env and fill in the server values." >&2
  exit 1
fi

# shellcheck disable=SC1090
source "$CONFIG_FILE"

: "${DEPLOY_SSH_TARGET:?Set DEPLOY_SSH_TARGET in .deploy.env}"
: "${REMOTE_DOCKER_CMD:?Set REMOTE_DOCKER_CMD in .deploy.env}"
: "${COMPOSE_SERVICE:?Set COMPOSE_SERVICE in .deploy.env}"

ssh "$DEPLOY_SSH_TARGET" bash -s -- "$REMOTE_DOCKER_CMD" "$COMPOSE_SERVICE" <<'REMOTE_SCRIPT'
set -euo pipefail
DOCKER_CMD="$1"
COMPOSE_SERVICE="$2"
"$DOCKER_CMD" logs --tail=300 "$COMPOSE_SERVICE"
REMOTE_SCRIPT
