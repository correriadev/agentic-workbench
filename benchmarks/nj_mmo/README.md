# `nj-mmo` Cross-Stack Benchmark Suite (`project-mapper` + `agent-ops`)

Cross-stack benchmark modeled after [Project Mapper benchmark](../project_mapper_v2/README.md) for a TypeScript multiplayer game monorepo (**Nx + Colyseus authoritative server + Three.js/Vite client + `libs/game-core` shared package + Drizzle/SQLite**).

## Pinned Fixture
- Repository: `https://github.com/tech-leads-club/nj-mmo`
- Commit: `7bba7272386357b8d5c19dd82906d13bd49f1bb9`
- Local checkout: `.work/nj-mmo`

## Part 1: `project-mapper` Frozen-Reader Evaluation (36 points)
1. Export a clean copy of `.work/nj-mmo` into an isolated workspace.
2. Run `project-mapper` to generate `docs/` (`README.md`, `.digest.md`, `.graph.json`, topic pages, and `patterns/`). Freeze `docs/`.
3. Give a fresh reader **only** [questions.txt](questions.txt) and the frozen `docs/` (exclude `server/`, `client/`, `libs/`, and `benchmarks/`). Ask for answers up to 70 words each citing map page, decisive file, symbol/test, and any missing evidence.
4. Score against [rubric.md](rubric.md) (3 criteria per question, 36 points total). Report unsupported claims separately.

## Part 2: `agent-ops` Blind A/B Coding Evaluation (4 tasks)
1. **Control:** Raw `.work/nj-mmo` copy (no `docs/`, no `.agents/ops/`, no `CLAUDE.md`/`AGENTS.md`).
2. **Treatment:** Frozen `docs/` + `agent-ops` output (`CLAUDE.md`, `AGENTS.md`, `.agents/ops/`).
3. Run a vanilla coding agent **without** `agentic-workbench` skills (`new-scope`, `qa-scope`, `execute-scope`) on the 4 tasks in [coding-tasks.md](coding-tasks.md) and grade against the A/B rubric.
