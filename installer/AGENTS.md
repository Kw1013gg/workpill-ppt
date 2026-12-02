<!-- shared-docker:managed -->
Docker tasks must first run `scripts/docker-dev.sh check`; execute Docker through `scripts/docker-dev.sh run -- docker ...`. Read `~/.codex/skills/shared-docker-development/SKILL.md` automatically. Concurrency is governed by real free space, not task counts. Reuse valid cache and clean task-owned temporary images on every exit; idle cache GC is maintenance. Do not bypass capacity, registered bases, shared-pool ownership or cleanup.
<!-- /shared-docker:managed -->

