# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 to 5 of 6 are done.

## Built

- `backend/`: FastAPI on SQLite. The database (`undercover.db` at the repo root, or `DATABASE_PATH`) is seeded from `data/` on first start with the 25 claims of the queue, all waiting. Read operations: `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `get_instructions`, `list_handlers`, `health`.
- The claim workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off_claim`. Statuses are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. An approval over $1,000.00 waits for sign-off, and `pay_claim` refuses it with `409` until a handler signs off; signing off pays the claim.
- `backend/instructions.md`: the agent's instructions, served read only. The agent loads them through the API at the start of each run.
- `agent/`: the UnderCover Agent. `run(claim_id, thread_id)` starts the claim, runs LangChain's `create_agent` with six API tools (`get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision`, `pay_claim`), and saves each tool call, tool result and reply as a step. A run that ends without a decision refers the claim.
- `dashboard/`: React in UnderCover's brand, light and dark. The queue (`#/`) shows a count for each status and every claim with its status, decision and payout, refreshed every 5 seconds. The claim page (`#/claims/CLM-1001`) shows the claim in full (story, items, documents, policy, earlier claims), the decision with its reason, policy section, payment and sign-off, and the agent's steps, refreshed every 2 seconds. A claim waiting for sign-off has a handler picker and a "Sign off and pay" button. The instructions page (`#/instructions`) shows the agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, the instructions, live steps, a decision and the sign-off. They run their own backend on port 8001 with `e2e-undercover.db`, reset each run, and their own dashboard on port 5174, so they never touch the dev database.

## Commands

- `npm run dev`: backend on http://localhost:8000 and dashboard on http://localhost:5173
- `npm run agent`: run the agent on every waiting claim, or `npm run agent -- CLM-1001` on one (needs the backend running and `OPENROUTER_API_KEY`)
- `npm run reset`: recreate the database with every claim waiting
- `npm run check`: every check
