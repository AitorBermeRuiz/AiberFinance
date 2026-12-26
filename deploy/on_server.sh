#!/bin/bash
# The server's side of a deploy: scripts/ship_commit.py unpacks the commit into incoming/, in
# the folder that holds .env, and runs this there. It builds the images, starts them and prints
# what the service answers when asked for its commit. The rest goes to deploy.log, because
# whatever is printed ends up in a public CI log.
set -euo pipefail

export AIBERFINANCE_COMMIT=$1
exec 3>&1 >deploy.log 2>&1 </dev/null

# Whole folders are replaced, so a file the commit no longer has is gone here too.
shopt -s dotglob
for new in incoming/*; do
  rm -rf "$(basename "$new")"
  mv "$new" .
done
rmdir incoming

# -p, because a COMPOSE_PROJECT_NAME in .env or in the shell wins over the file's own name: the
# app would then start on another, empty store. Only the containers' test uses another.
project=${DEPLOY_PROJECT:-aiberfinance}
compose=(docker compose -p "$project" --env-file .env -f deploy/compose.yaml)
# A build that fails leaves the running containers as they are.
"${compose[@]}" up --build --detach --wait
# Through the web, the way the app asks. nginx remembers the address of the service container
# that was replaced for a few seconds, so the first tries may fail.
answer=
for _ in {1..10}; do
  answer=$("${compose[@]}" exec -T web wget -q -O - http://127.0.0.1:8080/api/deploy) && break
  sleep 2
done
echo "$answer" >&3
# The images this deploy replaced; without this, each one stays on the disk.
docker image prune --force --filter "label=com.docker.compose.project=$project" || true
