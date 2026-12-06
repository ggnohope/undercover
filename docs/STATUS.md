# Status

The claims pilot from `docs/PLAN.md` is built. The harness from `docs/PLAN_HARNESS.md` is built on top of it: all six phases are done. One run of the agent works the whole queue, looks up the policy wording and the claims manual by section, and puts its own failures right.

The harness review in `docs/HUMAN_REVIEW_HARNESS.md` is implemented: every finding is fixed (see "Harness review" below), and `docs/PROCESS.md` and `docs/CODE_STANDARDS.md` now have the steps and checks that would have caught it.

## Built

- **`backend/`** is FastAPI on SQLite.
  - The database is `undercover.db` at the repo root, or the file named in `DATABASE_PATH`. On first start it is seeded from `data/` with the 25 claims of the queue, all waiting. Nothing reads `data/evals/` or `data/security/`.
  - **Migrations** are `backend/migrations/NNNN_name.sql`, applied in order when the backend starts; the database's `PRAGMA user_version` records the last one. A database made before migrations existed (at the pilot's or the harness's schema) is recognized and upgraded without losing a row. There is no migration command: start the backend. `npm run reset` still recreates the database from `data/`.
  - Read operations: `list_claims`, `get_claim` (with the sections read on the claim as `sections_read`), `get_policy` (with the plan's limits and the add-ons), `get_claim_history` (earlier claims only, no contact details), `list_sections`, `read_section`, `search_documents`, `get_instructions` (`queue` or `claim`), `list_handlers`, `list_steps`, `get_latest_run`, `get_run`, `list_missed_claims` and `health`.
  - Workflow operations on a claim: `start_claim`, `record_step`, `record_read`, `record_decision`, `pay_claim`, `sign_off_claim`, `finish_claim`, `release_claim` and `release_stopped_claims`. On a run: `create_run`, `plan_run`, `start_run_claim` and `finish_run`.
  - Every operation has an `operation_id`, a one-line docstring and only required inputs.
- **Documents.** The policy wording and the claims manual are split at their numbered `##` headings. `list_sections` gives a document's contents, `read_section` one section in full, and `search_documents` the paragraphs (at most 10) that mention a word or phrase.
- **Statuses** are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`, an enum with one transition table in `backend/claims.py`. Every write that checks a status runs in one `BEGIN IMMEDIATE` transaction, so parallel requests cannot both succeed.
- **Money** is whole cents in the database and an exact `Decimal` at the API (two decimal places), sent as a JSON number.
- **The $1,000 rule** is enforced by the backend. An approval over $1,000.00 goes to `awaiting_sign_off`, and `pay_claim` refuses it with `409` until a handler signs it off. Signing off pays the claim. A payout of exactly $1,000.00 needs no sign-off.
- **A decision's reason** must be two or three sentences; the API refuses any other with `422`.
- **Closing the agent's work** is the backend's. `finish_claim` refers a claim the agent left undecided and pays an approval within the limit it left unpaid. `release_claim` handles a failure: a claim failed before its decision goes back in the queue, and on its second failure it is referred for a handler; a claim failed after its decision keeps the decision and is settled. `release_stopped_claims` releases the claims a stopped run left in progress.
- **Runs** are the backend's too. A run is capped at a number of claims and starts only waiting claims within its cap (`start_run_claim`). It is planned once (`plan_run`), with waiting claims; each to-do item takes its status from its claim, so the list keeps itself up to date. `finish_run` is refused while a claim within the cap is still waiting (`list_missed_claims`).
- **Instructions** are in `backend/instructions/`: `queue.md` for the queue agent and `claim.md` for the claim agent. Each states the goal, what a good result is and where the knowledge lives, not a procedure. They are served read only by name, and each agent loads its own through the API.
- **`agent/`** is the UnderCover Agent, which reaches everything through the backend's API. The model is `deepseek/deepseek-v4.1-flash` at low reasoning effort, or the one in `MODEL_NAME`.
  - **The claim agent** (`decide_claim` in `agent/workflow.py`) starts fresh on each claim. Its tools are `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `search_documents`, `read_section` (which records the read), `record_decision` and `pay_claim`. Each step is recorded on the claim by middleware. On success the backend finishes the claim; on a failure (a timeout, a provider error or more than 60 steps) the backend releases it. Either way it returns one line.
  - **The queue agent** (`run_queue` in `agent/workflow.py`) works the queue in one run. Its tools are `list_waiting_claims`, `plan_run`, `work_claim` and `finish_run`. It plans the run, hands each claim to a fresh claim agent, tries a failed claim once more and finishes with a summary for the handlers. Claims are worked one at a time: a lock in the run's context holds back the parallel tool calls LangChain makes. If the queue agent stops without finishing, the harness works the claims it missed and finishes the run itself.
- **`dashboard/`** is React in UnderCover's brand, in light and dark mode.
  - The queue (`#/`) shows a count for each status, the current run's to-do list and summary (refreshed every 2 seconds), and each claim with its status, decision and payout (refreshed every 5 seconds). The intervals are named in `dashboard/src/usePolled.ts`.
  - The claim page (`#/claims/CLM-1001`) shows the claim in full: story, items, documents, policy and earlier claims. It also shows the decision with its reason, policy section, payment and sign-off, the sections the agent read and the agent's steps, all refreshed every 2 seconds. A claim waiting for sign-off has a handler picker and a "Sign off and pay" button.
  - The instructions page (`#/instructions`) shows both sets of instructions, read only.
  - **Contract test.** `dashboard/src/openapi.json` is the backend's schema (`npm run openapi`; a backend test fails when it is out of date). `dashboard/src/contract.test.ts` checks every request in `api.ts`, every fixture the tests stand in for the backend with, and every label map against it.
- **`e2e/`** has Playwright tests of the queue, the run's to-do list, the instructions, live steps and sections read, a decision and the sign-off.
  - They run their own backend on port 8001 with `e2e-undercover.db`, reset each run, and their own dashboard on port 5174, so they never touch the dev database.
  - They stand in for the agent by calling the API, so no model is called.

## Module layout

Dependencies point down each list; nothing imports a module above it.

**`agent/`**

- `__main__.py`: the command line. Reads the settings, builds the backend client and the model, and prints the results.
- `workflow.py`: how UnderCover uses the harness: `decide_claim`, `work_claims`, `run_queue` and `finish_left_run`. It reports what happened; the backend decides what a failure means.
- `tools.py`: the claim agent's and the queue agent's tools, with their contexts (`ClaimContext`, `QueueContext`) and `TOOL_ERRORS`, which returns the backend's refusals to the model.
- `harness.py`: runs any LangChain agent to the end: `chat_model`, the `StepRecorder` middleware, `AgentSpec` and `run_agent`, which returns the error that stopped the agent and logs its traceback. It knows nothing of UnderCover.
- `api.py`: `Backend`, the one client of the backend's API, one method per operation, and `BackendError`.
- `config.py`: `Settings`, read once from the environment and `.env`.

**`backend/`**

- `main.py`: the app, its startup (migrations) and how `NotFound` and `Conflict` become `404` and `409`.
- `routes/reference.py`, `routes/claims.py`, `routes/runs.py`: the routes, each a call to the rules or the views, with no conditions of their own.
- `runs.py`: the rules for a run: the cap, the plan and the to-dos that follow their claims, missed claims and finishing.
- `views.py`: the read-only views of claims, policies and customers.
- `claims.py`: the rules for a claim: statuses and transitions, deciding, paying, signing off, finishing and releasing.
- `documents.py` and `reference.py`: the documents by section, and the plans, handlers, payout limit and instructions, each loaded once on first use.
- `store.py`: all SQL on the data. `db.py`: connections, transactions, migrations and the seed.
- `schemas.py` (the API's models), `money.py` (cents and dollars) and `errors.py` are leaves that any module may use.

## Commands

- `npm run dev`: backend on http://localhost:8000 and dashboard on http://localhost:5173.
- `npm run agent`: run the queue agent over every waiting claim. `npm run agent -- --cap 5` caps the run at five claims, leaving the rest waiting; use it for trials. `npm run agent -- CLM-1001` works the claims named with a claim agent each, without a run. Needs the backend running and `OPENROUTER_API_KEY`. The model retries rate-limited calls.
- `npm run reset`: recreate the database with every claim waiting.
- `npm run openapi`: write the backend's schema for the dashboard's contract test, after a change to the API.
- `npm run check`: every check (Python, TypeScript, end-to-end), including the structure tests.

## Settings in `.env`

`.env` is gitignored. A variable already set in the shell wins over `.env`; that is how the e2e tests keep their own database and port, and how `MODEL_NAME= npm run agent` uses the default model.

- `OPENROUTER_API_KEY` (required for `npm run agent`): the OpenRouter key.
- `MODEL_NAME`: the agent's model. Unset, it is `deepseek/deepseek-v4.1-flash`. A `MODEL_NAME` in `.env` overrides the default, so remove it to use DeepSeek.
- `REASONING_EFFORT`: `low`, `medium` or `high`. Unset, it is `low` for the default model and the model's own default for a model in `MODEL_NAME`.
- `DATABASE_PATH`: the backend's SQLite file. Unset, it is `undercover.db` at the repo root.
- `BACKEND_URL`: where the agent and the dashboard's `/api` proxy reach the backend. Unset, it is port 8000 on this machine.

## Trial runs

Both on the default model, after `npm run reset`, with `npm run agent -- --cap 5`.

| Claim    | Phase 6 trial                   | After the review (2026-12-06)   |
| -------- | ------------------------------- | ------------------------------- |
| CLM-1001 | approve $420.00, paid           | approve $420.00, paid           |
| CLM-1008 | approve $2,240.00, for sign-off | approve $2,240.00, for sign-off |
| CLM-1011 | approve $1,150.00, for sign-off | approve $1,150.00, for sign-off |
| CLM-1018 | refer                           | refer                           |
| CLM-1010 | decline (9. General exclusions) | decline (9. General exclusions) |

No decision changed after the instructions were rewritten as goals. In the second trial the queue agent planned the five oldest claims with `plan_run`, every to-do item ended `done` on its own, no claim failed, each claim read 6 to 14 sections (9 to 12 before) and took 29 to 49 steps, every reason was two or three sentences (now enforced by the API), and the summary was six sentences. The other twenty claims stayed waiting.

## Harness review

Each finding in `docs/HUMAN_REVIEW_HARNESS.md`, with what was done.

- **A1** (backend access scattered): fixed. `agent/api.py` is the only client; tests pass a `Backend` built on `TestClient`.
- **A2** (module boundaries): fixed. The agent is the six modules above, with no `main.py`.
- **A3** (harness mixed with domain rules): fixed. The rules for a failed or unfinished claim, the cap and missed claims moved to the backend; `harness.py` is generic; tools are at module level and get state from `ToolRuntime`.
- **A4** (instructions are scripts): fixed. Both files state goals (19 and 15 lines). The reason's length and the to-do list are enforced by the backend. Trial above.
- **A5** (configuration): fixed. Only `agent/config.py` reads the environment, at startup.
- **A6** (logging): fixed. `logging` throughout, one broad `except` at the harness boundary, and a test that the traceback is logged.
- **A7** (module-wide lock): fixed. The lock is in `QueueContext`, with the comment that explains it, so it lasts as long as the run and holds whatever model is used.
- **A8** (naming and duplication): fixed. Names say what each function does; one dollar formatter per package.
- **B1** (`main.py` does everything): fixed. Routes, rules, views, SQL and the database are separate modules.
- **B2** (stringly typed status): fixed. `ClaimStatus` with one transition table and a table-driven test of every transition.
- **B3** (money as floats): fixed. Cents in the database (migration `0003`), `Decimal` at the API, with tests that a float such as 0.1 + 0.2 is refused and that $1,000.01 needs a sign-off where $1,000.00 does not.
- **B4** (non-atomic status checks): reproduced first. At `a387353`, eight parallel requests to pay, sign off or decide one claim gave a `500` (`sqlite3.IntegrityError`). Now one gets `200` and the rest `409`.
- **B5** (no migrations): fixed. Versioned migrations, and a test that upgrades a pilot database without losing a row.
- **B6** (data loaded at import): fixed. Loaded once on first use; a structure test fails on a read at import.
- **D1** (API types copied by hand): fixed with a contract test against the backend's OpenAPI schema, not generated types, so no new dependency was needed.
- **D2** (polling intervals): fixed. Named constants in `usePolled.ts`.

Where the work differs from the review:

- The backend went first, because the new agent needed its endpoints.
- `RunContext` became two contexts, `ClaimContext` and `QueueContext`, since the two agents need different things.
- A section read is recorded by the `read_section` tool, not by middleware: it is a domain event of that tool. Steps are recorded by middleware.
- A run is planned once, and its to-do list follows the claims, so the agent no longer ticks items off.
- `finish_claim` pays an approval within the limit that the agent left unpaid, which would otherwise stay stuck.
- The command line releases stopped claims before working named claims, as a run does.
- The routes and the read-only views were split out to meet the 300-line limit, which `claims.py` (354) and `main.py` (313) broke.

## Follow-ups

- The reason check counts a full stop followed by a space as the end of a sentence, so an abbreviation such as "e.g." counts as one. No reason in the trials used one.
- React components are limited to 100 lines rather than 40, since they are mostly markup; Python functions are limited to 40.
- A run cannot be planned again. If the queue agent needs a second plan, that needs a new operation.

## Blocking production, out of scope here

These need a product decision first.

- **Authentication.** `docs/SPEC.md` has no sign-in, but anyone who can reach the API can record decisions and pay claims, and sign-off trusts whatever `handler_id` it is sent.
- **Evaluation.** The agent's accuracy is not measured against `data/evals/`, so a change to the instructions can only be compared with an earlier trial, not scored.
- **Payments.** Real payments need idempotency keys and an audit trail.

## Not built yet

The agent has not been scored against the handlers' decisions in `data/evals/`; that comes in a later build. Sign-in, real payments and messages to customers are out of scope.
