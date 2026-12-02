#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
exec "/Users/K1000/.codex/skills/shared-docker-development/scripts/shared-docker.sh" --project "$root" "$@"
