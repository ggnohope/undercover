# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend and the dashboard.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage, including the structure tests
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Start with an **architecture** section, before any phase:
  - a module map: each module the plan adds or changes, with one line on what it is responsible for
  - the direction of dependencies: which module may import which, and what each exposes
  - where each rule lives: a rule that must always hold belongs in the backend, enforced in code; the agent's instructions hold only what needs judgment
- Split the work into phases, usually 5 or 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself. Write each one as a checkbox.
  - **Behavioral**: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server.
  - **Structural**: checks of the code itself that can be run, such as a new rule in `test_structure.py`, a `grep` that must find nothing, or a size limit. Every phase has at least one, or says why none applies.
- Then stop and wait until you are asked to implement the plan. The architecture is reviewed before any code is written.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. **Review your own diff.** Read `git status` and `git diff` against the checklist in `docs/CODE_STANDARDS.md`. Write the result under the phase in the plan, one line per checklist group: "ok", "n/a" or what you changed. `git status` must show only the files the phase meant to touch.
4. **Refactor when a trigger fires**, as its own commit, before the next phase:
   - a file over 300 lines or a Python function over 40 (the structure tests and ESLint fail on these)
   - a module importing another module's helper, or a second copy of the same logic
   - a rule enforced in more than one place
5. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
6. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## When the agent gets something wrong

1. First ask whether code should make the mistake impossible: a backend rule, a validator on the API, or a tool that cannot be called wrongly. If it must always hold, enforce it in code and test it there.
2. Only behavior that needs judgment goes in the instructions. Instructions state the goal, what done looks like, the limits, where the knowledge lives and the output. They are not a numbered procedure and never copy the claims manual.
3. Verify every change to the instructions with a capped trial run (`npm run reset`, then `npm run agent -- --cap 5`) and compare it with the last trial in `docs/STATUS.md`. Record any decision that changed, and why.

## Reviews

- Check each finding against the code before acting on it, and reproduce a bug before fixing it.
- Answer every finding: fixed, deferred with a reason in `docs/STATUS.md`, or disputed with evidence.
- Fix the root cause, then the process that let it through: a rule a test can check becomes a test (`agent/tests/test_structure.py`, `backend/tests/test_structure.py` or ESLint), not only a line in `docs/CODE_STANDARDS.md`.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- After a change to the API, run `npm run openapi` so the dashboard's contract test checks against it; a backend test fails until you do.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
