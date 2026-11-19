# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 to 3 of 6 are done.

## Built

- `backend/`: FastAPI on SQLite. The database (`undercover.db` at the repo root, or `DATABASE_PATH`) is seeded from `data/` on first start with the 25 claims of the queue, all waiting. Read operations: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `get_instructions`, `list_handlers`, `health`.
- The claim workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`. Statuses are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. An approval over $1,000.00 waits for sign-off, and `pay_claim` refuses it with `409` until a handler signs off; signing off pays the claim.
- `backend/instructions.md`: the agent's instructions, served read only. The agent loads them through the API at the start of each run.
- `agent/`: the UnderCover Agent. `run(claim_id, thread_id)` starts the claim, runs LangChain's `create_agent` with six API tools (`get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision`, `pay_claim`), and saves each tool call, tool result and reply as a step. A run that ends without a decision refers the claim.
- `dashboard/`: one page that shows whether the backend is up.
- `e2e/`: one test of that page.

## Commands

- `npm run dev`: backend on http://localhost:8000 and dashboard on http://localhost:5173
- `npm run agent`: run the agent on every waiting claim, or `npm run agent -- CLM-1001` on one (needs the backend running and `OPENROUTER_API_KEY`)
- `npm run reset`: recreate the database with every claim waiting
- `npm run check`: every check
