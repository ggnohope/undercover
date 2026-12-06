# Status

The claims pilot from `docs/PLAN.md` is built. All six phases are done.

The harness from `docs/PLAN_HARNESS.md` is being built. Phases 1 to 5 of 6 are done. The backend serves the policy wording and the claims manual by section (`list_sections`, `read_section`, `search_documents`) and records the sections the agent reads on a claim (`record_read`, shown in `get_claim` as `sections_read`). It stores runs and their to-do lists (`create_run`, `get_latest_run`, `write_todos`, `update_todo`, `finish_run`) and counts a claim's failures: `release_claim` puts a failed claim back in the queue, and refers it after a second failure. The new tables need `npm run reset` once on an existing database. The agent now works a claim with `work_claim`: a fresh claim agent on `deepseek/deepseek-v4.1-flash` that looks up sections with `list_sections`, `search_documents` and `read_section`, records what it read, and on a failure puts the claim back in the queue or refers it. `get_policy_wording` is gone, and the instructions are served by name (`/api/instructions/claim`). A `MODEL_NAME` in `.env` still overrides the default model. The queue agent (`agent/queue.py`) works the queue in one run: it writes and ticks off a to-do list, hands each claim to `work_claim` one at a time, stays within the cap, is refused `finish_run` while a claim within the cap is missed, and the harness finishes any run it leaves open. `npm run agent` runs the queue, `npm run agent -- --cap 5` caps it, and `npm run agent -- CLM-1001` works the claims named. The queue page shows the current run's to-do list and summary, refreshed every 2 seconds; the claim page shows what the agent read; the instructions page shows both sets of instructions.

## Built

- **`backend/`** is FastAPI on SQLite.
  - The database is `undercover.db` at the repo root, or the file named in `DATABASE_PATH`. On first start it is seeded from `data/` with the 25 claims of the queue, all waiting. Nothing reads `data/evals/` or `data/security/`.
  - Read operations: `list_claims`, `get_claim`, `get_policy` (with the plan's limits and the add-ons), `get_claim_history` (earlier claims only, no contact details), `get_policy_wording`, `get_instructions`, `list_handlers` and `health`.
  - Workflow operations: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`.
  - Every operation has an `operation_id`, a one-line docstring and only required inputs.
- **Statuses** are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`.
- **The $1,000 rule** is enforced by the backend. An approval over $1,000.00 goes to `awaiting_sign_off`, and `pay_claim` refuses it with `409` until a handler signs it off. Signing off pays the claim. A payout of exactly $1,000.00 needs no sign-off.
- **`backend/instructions.md`** holds the agent's instructions. They are served read only, and the agent loads them through the API at the start of each run.
- **`agent/`** is the UnderCover Agent, which reaches everything through the backend's API.
  - `run(claim_id, thread_id)` starts the claim and runs LangChain's `create_agent`. The model is `openai/gpt-6-luna` at low reasoning effort, or the one in `MODEL_NAME`.
  - It has six tools: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`.
  - It saves each tool call, tool result and reply as a step.
  - A run that ends without a decision refers the claim.
- **`dashboard/`** is React in UnderCover's brand, in light and dark mode.
  - The queue (`#/`) shows a count for each status, and each claim with its status, decision and payout. It refreshes every 5 seconds.
  - The claim page (`#/claims/CLM-1001`) shows the claim in full: story, items, documents, policy and earlier claims. It also shows the decision with its reason, policy section, payment and sign-off, and the agent's steps, all refreshed every 2 seconds. A claim waiting for sign-off has a handler picker and a "Sign off and pay" button.
  - The instructions page (`#/instructions`) shows the agent's instructions, read only.
- **`e2e/`** has Playwright tests of the queue, the instructions, live steps, a decision and the sign-off.
  - They run their own backend on port 8001 with `e2e-undercover.db`, reset each run, and their own dashboard on port 5174, so they never touch the dev database.
  - They stand in for the agent by calling the API, so no model is called.

## Commands

- `npm run dev`: backend on http://localhost:8000 and dashboard on http://localhost:5173.
- `npm run agent`: run the agent on every claim without a decision (including any a failed run left in progress), or `npm run agent -- CLM-1001` on one. Needs the backend running and `OPENROUTER_API_KEY`. The model retries rate-limited calls (OpenRouter's new-account limit is 20 requests a minute).
- `npm run reset`: recreate the database with every claim waiting.
- `npm run check`: every check (Python, TypeScript, end-to-end).

## Settings in `.env`

`.env` is gitignored. A variable already set in the shell wins over `.env`; that is how the e2e tests keep their own database and port.

- `OPENROUTER_API_KEY` (required for `npm run agent`): the OpenRouter key.
- `MODEL_NAME`: the agent's model. Unset, it is `openai/gpt-6-luna`.
- `REASONING_EFFORT`: `low`, `medium` or `high`. Unset, it is `low` for the default model and the model's own default for a model in `MODEL_NAME`.
- `DATABASE_PATH`: the backend's SQLite file. Unset, it is `undercover.db` at the repo root.
- `BACKEND_URL`: where the agent and the dashboard's `/api` proxy reach the backend. Unset, it is port 8000 on this machine.

## Not built yet

The agent has not been scored against the handlers' decisions in `data/evals/`; that comes in a later build. The claims manual, sign-in, real payments and messages to customers are out of scope for the pilot.
