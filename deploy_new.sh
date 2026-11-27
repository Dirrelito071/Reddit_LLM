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
: "${SERVER_PATH:?Set SERVER_PATH in .deploy.env}"
: "${REMOTE_DOCKER_CMD:?Set REMOTE_DOCKER_CMD in .deploy.env}"
: "${COMPOSE_SERVICE:?Set COMPOSE_SERVICE in .deploy.env}"

echo "[INFO] Deploying $COMPOSE_SERVICE to configured server..."

ssh "$DEPLOY_SSH_TARGET" bash -s -- \
  "$SERVER_PATH" "$REMOTE_DOCKER_CMD" "$COMPOSE_SERVICE" <<'REMOTE_SCRIPT'
set -euo pipefail
SERVER_PATH="$1"
DOCKER_CMD="$2"
COMPOSE_SERVICE="$3"
COMPOSE_FILE="$SERVER_PATH/docker-compose.yaml"

cd "$SERVER_PATH"
echo "[INFO] Pulling latest image from GHCR..."
"$DOCKER_CMD" compose -f "$COMPOSE_FILE" pull "$COMPOSE_SERVICE"
echo "[INFO] Restarting service with the pulled image..."
"$DOCKER_CMD" compose -f "$COMPOSE_FILE" up -d "$COMPOSE_SERVICE"
echo "[SUCCESS] Deployment complete."
"$DOCKER_CMD" compose -f "$COMPOSE_FILE" ps "$COMPOSE_SERVICE"
"$DOCKER_CMD" compose -f "$COMPOSE_FILE" logs --tail=10 "$COMPOSE_SERVICE"
REMOTE_SCRIPT
