#!/bin/bash
# Updates this server to the latest main on GitHub. GitHub Actions runs it after the tests pass.
# By hand: bash ~/zuri/deploy/deploy.sh
set -euo pipefail

main() {
  cd "$(dirname "$(readlink -f "$0")")/.."
  exec 9>/tmp/zuri-deploy.lock
  flock -w 600 9 # one deploy at a time

  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Files were edited on the server. Commit them to GitHub or undo them first:"
    git status --short --untracked-files=no
    exit 1
  fi

  git fetch -q origin main
  git merge -q --ff-only origin/main
  echo "Deploying $(git log -1 --format='%h %s')"

  if ! docker compose up -d --build --quiet-pull --wait --wait-timeout 180; then
    docker compose ps -a
    docker compose logs --tail 30 migrate api agent
    exit 1
  fi
  echo "Zuri is healthy at $(git rev-parse --short HEAD)"
}

main "$@"
