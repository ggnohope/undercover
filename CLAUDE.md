# CLAUDE.md

## Project overview

UnderCover Travel Insurance — a claims platform built over a 3-week course ("AI FDE: The Forward Deployed Engineer & Agentic AI Architect"). Three components: a FastAPI backend, a React dashboard, and an AI claims agent powered by LangChain on OpenRouter.

## Quick reference

| What | Command |
|---|---|
| Install everything | `uv sync && npm install` |
| Start dev (backend + dashboard) | `npm run dev` |
| Backend only | `npm run dev:backend` |
| Dashboard only | `npm run dev:dashboard` |
| Run all checks | `npm run check` |
| Python checks (ruff, pyright, pytest) | `npm run check:python` |
| TypeScript checks (prettier, eslint, tsc, vitest) | `npm run check:ts` |
| E2E tests | `npm run e2e` |
| Format code | `npm run format` |

Backend: http://localhost:8000, Dashboard: http://localhost:5173 (Vite proxies `/api` to backend).

## Tech stack

- **Backend** (`backend/`): Python 3.12, FastAPI, SQLite. Managed by uv — always `uv run`, never `python3`.
- **Agent** (`agent/`): LangChain `create_agent` on OpenRouter. Default model: `openai/gpt-6-luna`. Override with `MODEL_NAME` env var.
- **Dashboard** (`dashboard/`): React 19, Vite, TypeScript strict mode.
- **E2E** (`e2e/`): Playwright.
- **Python deps**: root `pyproject.toml`. **Node deps**: root `package.json`.

## Project structure

```
backend/          FastAPI backend (Python)
  main.py         App, startup, error handlers
  routes/         HTTP routes (reference, claims, runs)
  claims.py       Claim rules; runs.py: run rules; views.py: read views
  store.py        All SQL; db.py: connections, migrations, seed
  migrations/     Versioned schema changes (NNNN_name.sql)
  tests/          pytest tests
agent/            LangChain claims agent (Python)
  __main__.py     Entry point (`npm run agent`)
  workflow.py     decide_claim, run_queue: UnderCover on the harness
  harness.py      Generic agent runner; tools.py: tools; api.py: backend client
  tests/          pytest tests
dashboard/        React dashboard (TypeScript)
  src/            Components, entry point
  index.html      HTML shell
  vite.config.ts  Vite + vitest config
e2e/              Playwright end-to-end tests
data/             Business data (claims, policies, customers, plans, etc.)
  evals/          HELD-OUT answer key — never open unless asked
docs/             Product docs, specs, plans, standards
labs/             Course notebooks and build briefs
context/          Data governance files (Week 3 Day 3)
guides/           Course reference guides
setup/            Setup notebook and installation steps
```

## Code standards

- Keep it simple. No overcomplication.
- Comments only when necessary.
- No overly defensive code — handle exceptions only when needed.
- TypeScript: strict mode, never `any`.
- Python: ruff (lint + format), pyright for type checking.
- 80% test coverage required (both Python and TypeScript).
- Tests never call a real model — use stubs.

## Git and commit rules

- Pre-commit hook (lefthook): formats staged files, runs checks for changed language.
- Never `git commit --no-verify`.
- Never push unless explicitly asked.
- Never lower thresholds or disable rules to pass checks.
- Never use `git switch` — course uses `git checkout` for branch changes.
- After switching branches: `uv sync && npm install`, then check `docs/STATUS.md`.

## Environment

- OpenRouter API key: `OPENROUTER_API_KEY` in `.env`
- Optional model override: `MODEL_NAME` in `.env` (e.g. `openrouter/free`)
- `.env` is gitignored — stays across branch switches.

## Key constraints

- `data/evals/` is off-limits to the agent and to you unless explicitly asked.
- Build only what `docs/` asks for — no building ahead.
- Amounts in US dollars.
- Everything must work on Windows (scripts as `uv run` commands or `.mjs` files).
- Keep `docs/STATUS.md` up to date as you build.

## Current status

Pilot and harness built, and the harness review (`docs/HUMAN_REVIEW_HARNESS.md`) implemented. See `docs/STATUS.md` for the module layout and latest state.

## Build process

1. Read `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/BRAND.md`, `docs/STATUS.md` before any work.
2. Plan goes in `docs/PLAN*.md` — no code during planning.
3. Implement phase by phase: build, test, verify success criteria, update plan + status, commit.
4. Run `npm run check` before handing off.

## Brand (for dashboard UI)

- Fonts: Instrument Sans (body), Instrument Serif (accent), JetBrains Mono (code/numbers)
- Primary: Sea Green `#06D6A0` | Secondary: Marigold `#FFC145` | Tertiary: Coral `#F78C6B`
- Info: Cerulean `#118AB2` | Alert: Raspberry `#EF476F`
- Light bg: `#F0F4F5` | Dark bg: `#04232E`
- See `docs/BRAND.md` for full guidelines.
