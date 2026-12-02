#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
entry="${CODEX_HOME:-$HOME/.codex}/skills/shared-docker-development/scripts/shared-docker.sh"
if [ ! -x "$entry" ]; then
    printf 'Docker 开发测试需要 shared-docker-development，未找到可执行入口 %s\n' "$entry" >&2
    exit 127
fi
exec "$entry" --project "$root" "$@"
