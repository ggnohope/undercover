# Status

The claims pilot from `docs/PLAN.md` is built. The harness from `docs/PLAN_HARNESS.md` is built on top of it: all six phases are done. One run of the agent now works the whole queue, looks up the policy wording and the claims manual by section, and puts its own failures right.

A database created before the harness needs `npm run reset` once, for the new tables and the `failures` column.

## Built

- **`backend/`** is FastAPI on SQLite.
  - The database is `undercover.db` at the repo root, or the file named in `DATABASE_PATH`. On first start it is seeded from `data/` with the 25 claims of the queue, all waiting. Nothing reads `data/evals/` or `data/security/`.
  - Read operations: `list_claims`, `get_claim` (with the sections read on the claim as `sections_read`), `get_policy` (with the plan's limits and the add-ons), `get_claim_history` (earlier claims only, no contact details), `list_sections`, `read_section`, `search_documents`, `get_instructions`, `list_handlers`, `get_latest_run` and `health`.
  - Workflow operations: `start_claim`, `record_step`, `list_steps`, `record_read`, `record_decision`, `pay_claim`, `sign_off_claim` and `release_claim`; and for runs, `create_run`, `write_todos`, `update_todo` and `finish_run`.
  - Every operation has an `operation_id`, a one-line docstring and only required inputs.
- **Documents.** The policy wording and the claims manual are split at their numbered `##` headings. `list_sections` gives a document's contents, `read_section` one section in full, and `search_documents` the paragraphs (at most 10) that mention a word or phrase.
- **Statuses** are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`.
- **The $1,000 rule** is enforced by the backend. An approval over $1,000.00 goes to `awaiting_sign_off`, and `pay_claim` refuses it with `409` until a handler signs it off. Signing off pays the claim. A payout of exactly $1,000.00 needs no sign-off.
- **Retry, then refer.** Each claim counts its failures. `release_claim` puts a claim that failed before its decision back in the queue; on its second failure it refers the claim for a handler instead, with the error as the reason.
- **Instructions** are in `backend/instructions/`: `queue.md` for the queue agent and `claim.md` for the claim agent. They are served read only by name (`/api/instructions/queue`, `/api/instructions/claim`), and each agent loads its own through the API.
- **`agent/`** is the UnderCover Agent, which reaches everything through the backend's API. The model is `deepseek/deepseek-v4.1-flash` at low reasoning effort, or the one in `MODEL_NAME`.
  - **The claim agent** (`run_claim(claim_id, thread_id)` in `agent/main.py`) starts fresh on each claim. Its tools are `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `search_documents`, `read_section`, `record_decision` and `pay_claim`. It saves each tool call, tool result and reply as a step, and records each section it reads. A claim agent that ends without a decision refers the claim. `work_claim(claim_id)` wraps it: on a timeout, a provider error or more than 60 steps it releases the claim (back in the queue, or referred on a second failure), and returns one line either way.
  - **The queue agent** (`run_queue(cap, thread_id)` in `agent/queue.py`) works the queue in one run. Its tools are `list_waiting_claims`, `write_todos`, `update_todo`, `work_claim` and `finish_run`. It plans the run as a to-do list, hands each claim to a fresh claim agent and ticks the list off, tries a failed claim once more, and finishes with a summary for the handlers.
  - **The harness keeps the run's rules in code.** Claims are worked one at a time. A run works at most `cap` distinct claims, and only claims that are `waiting`, so no claim is decided or paid twice. `finish_run` is refused while a claim within the cap is still waiting. If the queue agent stops or fails without finishing, the harness works the claims it missed and finishes the run itself. A claim left `in_progress` by a run that was stopped counts as a failure and is released at the start of the next run.
- **`dashboard/`** is React in UnderCover's brand, in light and dark mode.
  - The queue (`#/`) shows a count for each status, the current run's to-do list and summary (refreshed every 2 seconds), and each claim with its status, decision and payout (refreshed every 5 seconds).
  - The claim page (`#/claims/CLM-1001`) shows the claim in full: story, items, documents, policy and earlier claims. It also shows the decision with its reason, policy section, payment and sign-off, the sections the agent read and the agent's steps, all refreshed every 2 seconds. A claim waiting for sign-off has a handler picker and a "Sign off and pay" button.
  - The instructions page (`#/instructions`) shows both sets of instructions, read only.
- **`e2e/`** has Playwright tests of the queue, the run's to-do list, the instructions, live steps and sections read, a decision and the sign-off.
  - They run their own backend on port 8001 with `e2e-undercover.db`, reset each run, and their own dashboard on port 5174, so they never touch the dev database.
  - They stand in for the agent by calling the API, so no model is called.

## Commands

- `npm run dev`: backend on http://localhost:8000 and dashboard on http://localhost:5173.
- `npm run agent`: run the queue agent over every waiting claim. `npm run agent -- --cap 5` caps the run at five claims, leaving the rest waiting; use it for trials. `npm run agent -- CLM-1001` works the claims named with a claim agent each, without a run. Needs the backend running and `OPENROUTER_API_KEY`. The model retries rate-limited calls.
- `npm run reset`: recreate the database with every claim waiting.
- `npm run check`: every check (Python, TypeScript, end-to-end).

## Settings in `.env`

`.env` is gitignored. A variable already set in the shell wins over `.env`; that is how the e2e tests keep their own database and port, and how `MODEL_NAME= npm run agent` uses the default model.

- `OPENROUTER_API_KEY` (required for `npm run agent`): the OpenRouter key.
- `MODEL_NAME`: the agent's model. Unset, it is `deepseek/deepseek-v4.1-flash`. A `MODEL_NAME` in `.env` overrides the default, so remove it to use DeepSeek.
- `REASONING_EFFORT`: `low`, `medium` or `high`. Unset, it is `low` for the default model and the model's own default for a model in `MODEL_NAME`.
- `DATABASE_PATH`: the backend's SQLite file. Unset, it is `undercover.db` at the repo root.
- `BACKEND_URL`: where the agent and the dashboard's `/api` proxy reach the backend. Unset, it is port 8000 on this machine.

## Trial run

After `npm run reset`, `npm run agent -- --cap 5` on the default model worked five claims on its own: CLM-1001 approved for $420.00 and paid, CLM-1008 approved for $2,240.00 and CLM-1011 for $1,150.00 (both waiting for sign-off), CLM-1018 referred and CLM-1010 declined. The other twenty stayed waiting, every to-do item ended `done`, and each claim read 9 to 12 sections. Two reasons ran to four sentences, adding the sign-off note; `claim.md` now leaves that out, and a rerun of those two claims gave three sentences each.

## Not built yet

The agent has not been scored against the handlers' decisions in `data/evals/`; that comes in a later build. Sign-in, real payments and messages to customers are out of scope.
