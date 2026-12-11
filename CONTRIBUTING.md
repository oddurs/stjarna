# Contributing to Stjarna

Stjarna uses an isolated worktree workflow so parallel contributors and automated workers never share a checkout or commit directly to `main`.

## Core Rules

1. **Never commit to `main`.** `main` advances only through squash-merged pull requests that pass CI.
2. **One unit of work, one worktree, one branch, one PR.** Worktrees live under `../.worktrees/stjarna/<branch>/`.
3. **Branch naming:** `<type>/<slug>`, where `<type>` is one of `feat`, `fix`, `chore`, `docs`, `perf`, `refactor`, or `test`.
4. **Conventional Commits:** `<type>(<scope>)?: <imperative summary>`, subject at most 72 characters, no trailing period. The body explains why; the diff explains what.
5. **Local and CI parity:** Every PR passes `./scripts/task fmt:check`, `./scripts/task lint`, `./scripts/task test:fast`, and `./scripts/task build`. Never bypass hooks with `--no-verify`.

## Setup

Enable the repository hooks once per clone:

```bash
git config core.hooksPath .githooks
./scripts/agent doctor
```

## Worktree Workflow (`scripts/agent`)

```bash
# 1. Verify environment, hooks, virtualenv, ruff, gh auth, and active worktrees
./scripts/agent doctor

# 2. Start an isolated worktree and branch from origin/main (auto-symlinks .venv, web/node_modules, data)
wt="$(./scripts/agent start feat/my-change)"
cd "$wt"

# 3. Run checks (add --fast for fmt:check + lint + test:fast + build)
./scripts/agent check --fast

# 4. Stage files and create a validated Conventional Commit
git add -A
./scripts/agent commit "feat: add my change" "Explain why this change is needed."

# 5. Rebase onto origin/main if main advanced
./scripts/agent sync

# 6. Push branch, open PR, and optionally enable auto-merge
./scripts/agent pr --auto

# 7. After merge, remove the worktree and local branch
./scripts/agent done feat/my-change
```

Use `./scripts/agent list` to inspect all active worktrees, `./scripts/agent status` to inspect the current worktree and open PR, and `./scripts/agent prune` to prune stale worktree metadata and list merged local branches. See [AGENTS.md](AGENTS.md) for the concise engineering contract.

## Task Seam (`scripts/task`)

Local development, `.githooks/pre-commit`, and `.github/workflows/ci.yml` call the same verbs:

- `./scripts/task fmt` — sort imports and format `starnoodle/` and `tests/` with `ruff`
- `./scripts/task fmt:check` — verify formatting without modifying files
- `./scripts/task lint` — run `compileall` and `ruff check`
- `./scripts/task test:fast` — run unit tests under `tests/unit/`
- `./scripts/task test` — run full unit and local-data integration suite
- `./scripts/task build` — sync catalog outputs, typecheck, and build `web/`
- `./scripts/task check` — run `fmt:check`, `lint`, `test`, and `build`

## Git Hooks

- `.githooks/pre-commit`: blocks commits on `main`/`master`, rejects staged `.env` files (except `.env.example`), blocks disallowed attribution text, and runs `fmt:check`, `lint`, and `test:fast`.
- `.githooks/commit-msg`: enforces Conventional Commits, the 72-character subject limit, no trailing period, and zero disallowed attribution text.
