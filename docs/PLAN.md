# Plan: the claims pilot

This plan builds what `docs/SPEC.md` asks for: a backend that holds the claims and enforces the rules, the UnderCover Agent that decides claims through the backend's API, and a dashboard where the claims team watches the queue, reads each decision, follows the agent step by step, reads its instructions and signs off large payouts.

It runs in six phases. Each one builds on the last, ends with every check green, and is committed on its own.

## The approach in brief

- **The backend owns the data and the rules.** It seeds a SQLite database from `data/` and enforces every rule itself, above all the $1,000 sign-off limit. The agent cannot get around a rule, because the rule lives in the operation it calls rather than in its prompt.
- **The agent is thin.** It reads the claim, the policy, the claim history and the policy wording through API tools. It then records a decision and, when allowed, pays through the API. A small runner around it marks the claim as started and saves each step to the backend as it happens.
- **The dashboard only reads and signs off.** It polls the API, so the team sees claims move and steps arrive without reloading.

## Decisions for review

1. **The agent is started from the command line** with `npm run agent` for every undecided claim or `npm run agent -- CLM-1001` for one claim. The spec asks for the team to *see* the queue and the agent's progress, not to start runs, and this keeps model code out of the backend. A "Run" button can come later if it's wanted.
2. **Signing off pays.** When a handler signs off an approved claim over $1,000, the backend records the sign-off and makes the payment in one step. If the agent tries to pay such a claim itself, the backend refuses with `409`.
3. **Four statuses.** The four statuses are `waiting`, `in_progress`, `awaiting_sign_off` and `decided`. The dashboard labels them Waiting, In progress, Waiting for sign-off and Decided. A referred claim is decided, with the decision `refer` and a $0.00 payout.
4. **The claim history excludes contact details.** The agent needs a customer's earlier claims but not their address, phone or date of birth, so the history operation returns only the earlier claims.
5. **The instructions live in the backend**, in `backend/instructions.md`. They are served read-only to the dashboard and to the agent, which loads them at the start of each run, as `docs/TECH_STACK.md` requires.
6. **The runner records the steps, not the model.** Each tool call, tool result and reply is saved by the code that runs the agent, so the trail is complete even when the model is sloppy.
7. **Data storage is split.** Claims, policies and customers are seeded into SQLite, along with everything that changes: decisions, steps, sign-offs and payments. Plans, handlers, company settings and the policy wording never change, so they are read from `data/` directly.
8. **The end-to-end tests get their own database and ports** (backend 8001, dashboard 5174), reseeded on every run, so `npm run check` never wipes the claims you are working with in development.
9. **The dashboard has no router library.** It has three pages, which use hash routes: `#/`, `#/claims/CLM-1001` and `#/instructions`.

## Not in this build

These follow the spec's "Not for now" list:

- The claims manual. The agent works from the policy wording alone.
- Sign-in.
- Real payments. A payment is a database record.
- Messages to customers.

These are also left out:

- Scoring the agent against `data/evals/`, which comes in a later build. Nothing in this build opens that folder or `data/security/`.
- `data/knowledge.json` and `data/policy_wording_short.md`.

## The API

Every operation has an `operation_id`, a one-line docstring and only required inputs. Request bodies are Pydantic models. A business-rule failure returns `409` with a plain message, and an unknown id returns `404`.

| Method | Path | `operation_id` | What it does |
|---|---|---|---|
| GET | `/api/health` | `health` | Already built |
| GET | `/api/claims` | `list_claims` | The queue: each claim's id, customer name, type, summary, amount claimed, submitted date, status, decision and payout |
| GET | `/api/claims/{claim_id}` | `get_claim` | One claim in full, with its status, decision, sign-off and payment |
| GET | `/api/policies/{policy_id}` | `get_policy` | The policy, with its plan's limits and the details of its add-ons |
| GET | `/api/customers/{customer_id}/claim-history` | `get_claim_history` | The customer's earlier claims, with no contact details |
| GET | `/api/policy-wording` | `get_policy_wording` | The policy wording as Markdown |
| GET | `/api/instructions` | `get_instructions` | The agent's instructions as Markdown |
| GET | `/api/handlers` | `list_handlers` | The claims handlers, used for sign-off |
| POST | `/api/claims/{claim_id}/start` | `start_claim` | Moves a claim from `waiting` (or `in_progress`, for a rerun) to `in_progress` |
| POST | `/api/claims/{claim_id}/steps` | `record_step` | Saves one step, given `text` |
| GET | `/api/claims/{claim_id}/steps` | `list_steps` | The claim's steps, oldest first, each with its time |
| POST | `/api/claims/{claim_id}/decision` | `record_decision` | Saves `decision`, `payout`, `reason` and `policy_section` |
| POST | `/api/claims/{claim_id}/payment` | `pay_claim` | Pays the claim, given `amount` |
| POST | `/api/claims/{claim_id}/sign-off` | `sign_off_claim` | A handler signs off, given `handler_id`, and the claim is paid |

**`record_decision`** follows these rules:

- The claim must be `in_progress`. A second decision returns `409`.
- `decision` is `approve`, `decline` or `refer`.
- An approval needs a payout above $0.00. A decline or a referral needs a payout of exactly $0.00.
- `reason` and `policy_section` must not be empty.
- An approval with a payout over the limit in `data/company.json` ($1,000.00) moves the claim to `awaiting_sign_off`. Every other decision moves it to `decided`.

**`pay_claim`** returns `409` in each of these cases:

- The claim is not approved.
- The claim is already paid.
- The amount is not the approved payout.
- The payout is over $1,000.00 and no handler has signed off. The message is "A payout over $1,000.00 needs a handler's sign-off."

**`sign_off_claim`** returns `409` unless the claim is `awaiting_sign_off`, and `404` for an unknown handler. It records the handler and the time, makes the payment and moves the claim to `decided`.

The agent's tools are `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. It has no tool to start a claim, record steps or sign off. Those belong to the runner and the handlers.

---

## Phase 1: Backend records and read API

**What it builds.** The claims database and every read operation, so that the agent and the dashboard have something real to read.

- `backend/db.py`:
  - opens the SQLite file named by `DATABASE_PATH` (default `undercover.db` at the repo root, which is already gitignored)
  - creates the tables (claims, policies, customers, decisions, steps, sign_offs, payments)
  - seeds claims, policies and customers from `data/`, with every claim `waiting`
  - resets the database when run as `uv run -m backend.db`
- `backend/main.py`: seeds the database on startup if the file doesn't exist, and adds the read operations in the table above.
- `backend/instructions.md`: a first version of the agent's instructions, completed in Phase 3.
- `package.json`: a `reset` script (`uv run -m backend.db`).
- Tests:
  - `backend/tests/conftest.py`, a client on a fresh database in a temporary folder
  - `backend/tests/test_read_api.py`
  - `backend/tests/test_openapi.py`, which checks every operation for an `operation_id`, a description and only required inputs

**Success criteria**

- [x] `uv run pytest backend -q` passes, covering every read operation and the 404 for each kind of unknown id.
- [x] `test_openapi.py` passes: every operation has an `operation_id` and a description, and has no optional parameters.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] With `npm run dev:backend` running, `curl -s http://localhost:8000/api/claims` returns 25 claims, `CLM-1001` to `CLM-1025`, all `waiting`, each with the customer's name.
- [x] `curl -s http://localhost:8000/api/claims/CLM-1001` returns:
  - the story, 3 items and 4 documents
  - `amount_claimed` 420.0
  - status `waiting`
  - `decision`, `sign_off` and `payment` all `null`
- [x] `curl -i http://localhost:8000/api/claims/CLM-1901` returns `404`, because the security claim is not in the queue.
- [x] `curl -s http://localhost:8000/api/policies/POL-2001` returns the Premium plan with its limits ($800 trip delay maximum, 6-hour waiting period, $50 deductible) and no add-ons.
- [x] `curl -s http://localhost:8000/api/customers/CUS-3001/claim-history` returns one earlier claim, `CLM-0412`, and no email, phone, address or date of birth.
- [x] `/api/policy-wording` returns text starting `# UnderCover Travel Insurance: Policy Wording`, and `/api/instructions` returns the contents of `backend/instructions.md`.
- [x] `/api/handlers` returns the three handlers.
- [x] The database survives a restart: after the backend restarts, the claims are still there.
- [x] `npm run reset` recreates the database with 25 claims, all `waiting`.
- [x] `grep -rn "evals" backend agent dashboard/src` finds nothing.

## Phase 2: Backend claim workflow and the $1,000 rule

**What it builds.** The write operations: starting a claim, recording steps, recording a decision, paying and signing off. This includes the rule that blocks a payment over $1,000 until a handler signs off.

- `backend/main.py`: the write operations, the request models and the rules described in "The API" above.
- `backend/tests/test_workflow.py`, testing each rule on its own, plus the two full paths:
  - a claim of $1,000 or less: start, decide, pay, decided
  - a claim over $1,000: start, decide, `awaiting_sign_off`, payment refused, sign-off, paid, decided

**Success criteria**

- [x] `uv run pytest backend -q` passes, with a test for each of these:
  - start: from `waiting` and from `in_progress`, and `409` from `decided`
  - steps: recorded and listed oldest first
  - decision: each validation rule, and `409` for a second decision
  - payment: `409` for each refusal, and `409` for a second payment
  - sign-off: `409` when not awaiting, and `404` for an unknown handler
  - both full paths
- [x] A payout of exactly $1,000.00 is paid without sign-off, while $1,000.01 goes to `awaiting_sign_off` and is refused without one.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] A walkthrough with `curl` on CLM-1002 against the dev backend (reset afterwards with `npm run reset`):
  1. `start` returns status `in_progress`.
  2. `decision` with `{"decision": "approve", "payout": 1100, "reason": "...", "policy_section": "5. Baggage and Personal Effects"}` returns status `awaiting_sign_off`.
  3. `payment` with `{"amount": 1100}` returns `409` and "A payout over $1,000.00 needs a handler's sign-off."
  4. `sign-off` with `{"handler_id": "HND-01"}` returns status `decided`.
  5. `GET /api/claims/CLM-1002` shows the sign-off by HND-01 and a payment of 1100.0.
- [x] A step posted to `/api/claims/CLM-1001/steps` shows up in `GET /api/claims/CLM-1001/steps` with a time.

## Phase 3: The UnderCover Agent

**What it builds.** The agent that works a claim from start to finish through the API, and the command that runs it over the queue.

- `agent/main.py`:
  - **Tools.** The six tools listed under "The API", each a thin `httpx` call. Each tool returns the backend's response body, including an error body, so the model reads messages like "needs a handler's sign-off" instead of crashing.
  - **`run(claim_id, thread_id)`.** It does five things, in order:
    1. Starts the claim.
    2. Loads the instructions from `/api/instructions`.
    3. Runs `create_agent` and streams its updates.
    4. Records each tool call, each tool result (shortened) and the final reply as a step.
    5. Returns the reply.
  - **No decision at the end.** If the model finishes without recording a decision, the runner refers the claim with the reason "The agent finished without a decision", so that no claim is left in progress.
- `agent/__main__.py`: `uv run -m agent CLM-1001` runs one claim, and `uv run -m agent` runs every claim without a decision (`waiting`, or `in_progress` if a failed run left it there) in queue order, printing each claim's id and decision.
- `package.json`: an `agent` script (`uv run -m agent`).
- `backend/instructions.md`, the full instructions:
  - Read the claim, the policy, the claim history and the policy wording.
  - Decide from the policy wording alone.
  - Work out the payout as section 10 of the wording describes:
    1. Take the eligible amount of each item, capped at the per-item limit.
    2. Take off what others have paid.
    3. Take off the deductible where it applies.
    4. Cap the result at the benefit maximum.
  - Refer the claim when a document is missing or the claim needs a person's judgment.
  - Record the decision with a reason of two or three sentences and the policy section, such as "3. Trip Delay".
  - Pay approved claims of $1,000.00 or less, and leave larger ones for a handler's sign-off.
- `agent/tests/test_agent.py`: every test uses the stub model and `TestClient`, and none calls a model.

**Success criteria**

- [x] `uv run pytest agent -q` passes, with these tests:
  - Each tool reaches the right operation and returns its body.
  - `run` on CLM-1001 with a scripted model (read the claim, the policy, the history and the wording, approve $420.00, pay $420.00) leaves the claim `decided` and paid $420.00, with a step for every tool call, tool result and the reply.
  - `run` on CLM-1002 with a scripted model that approves $1,150.00 and then tries to pay it: the tool returns the `409` message, no payment exists, and the claim is `awaiting_sign_off`.
  - `run` with a scripted model that never decides leaves the claim referred, with the reason "The agent finished without a decision".
  - The system prompt the stub model receives is the text of `backend/instructions.md`.
  - The CLI runs one claim, or every `waiting` claim, with `run` stubbed.
- [x] `grep -rnE "open\(|data/" agent --include=*.py` finds nothing, because the agent reads only through the API.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] A live run with the dev backend up: `npm run agent -- CLM-1001` calls OpenRouter (a few cents, or free with `MODEL_NAME=openrouter/free`) and prints a decision. `GET /api/claims/CLM-1001` shows that decision, with a reason of two or three sentences and a policy section, and `/steps` shows each tool call in order.
- [x] A live run of `npm run agent -- CLM-1003` ($3,800 emergency medical): if the agent approves more than $1,000, the claim is `awaiting_sign_off` with `payment` `null`. Then `npm run reset`.

## Phase 4: Dashboard shell, brand, queue and instructions

**What it builds.** The dashboard's frame and two of its three pages: the queue and the agent's instructions, both in UnderCover's brand.

- `dashboard/index.html`: the Google Fonts (Instrument Sans, Instrument Serif, JetBrains Mono) and the title "UnderCover Claims".
- `dashboard/src/styles.css`:
  - the brand colors as tokens, with light and dark mode through `prefers-color-scheme`
  - rounded panels with no outline
  - JetBrains Mono for ids and amounts
- `dashboard/src/api.ts`: the response types and fetch helpers. Strict types, never `any`.
- `dashboard/src/format.ts`: money as `$1,250.00`, and labels for statuses, decisions and claim types.
- `dashboard/src/App.tsx`: the header with the Queue and Instructions links, and the hash routing.
- `dashboard/src/Badges.tsx`: the status and decision badges. The status badge uses Sea Green for Decided, Marigold for In progress, Coral for Waiting for sign-off and Cerulean for Waiting, with the text darkened for small type as `docs/BRAND.md` asks.
- `dashboard/src/QueuePage.tsx`:
  - a count for each status
  - a table of claims: id, customer, type, amount claimed, submitted date, status, decision and payout, with each id linking to its claim
  - a refresh every 5 seconds
- `dashboard/src/InstructionsPage.tsx`: the instructions as read-only text, marked "Read only".
- **The end-to-end setup.** It runs on its own database and ports:
  - `playwright.config.ts` runs the backend on port 8001 with `DATABASE_PATH=e2e-undercover.db` and resets that database first, then runs the dashboard on port 5174.
  - `dashboard/vite.config.ts` reads the proxy target from `BACKEND_URL`, defaulting to `http://127.0.0.1:8000`.
- Tests: vitest tests next to each component. `e2e/health.spec.ts` is replaced by `e2e/queue.spec.ts` and `e2e/instructions.spec.ts`.

**Success criteria**

- [x] `npx vitest run --root dashboard` passes, with these tests:
  - The queue renders the claims, the status counts and the amounts as `$1,150.00`.
  - Each claim id links to `#/claims/<id>`.
  - The queue shows a plain error message when the API fails.
  - The instructions page renders the text.
- [x] `npm run check:ts` passes: Prettier, ESLint, tsc, and vitest with coverage of at least 80%.
- [x] `npm run e2e` passes: the queue lists 25 claims with their statuses (CLM-1025, which no test changes, shows Waiting), and the instructions page shows the instructions. The count "Waiting 25" is checked in the browser below instead, because the Phase 5 end-to-end tests change some claims while the queue test runs.
- [x] Running `npm run e2e` with the dev backend up doesn't change the dev database. `curl http://localhost:8000/api/claims` returns the same statuses before and after.
- [x] In the browser, at http://localhost:5173 (checked with Playwright's bundled Chromium from a script, because the Playwright MCP server needs Google Chrome, which isn't installed):
  - The queue shows the header, the four status counts ("Waiting 25") and 25 rows.
  - Ids and amounts are in JetBrains Mono, and the text is in Instrument Sans.
  - The page background is `#F0F4F5`, and `#04232E` with dark mode emulated.
  - Clicking Instructions shows the instructions.
  - Nothing in the console is an error.

## Phase 5: Dashboard claim page, live steps and sign-off

**What it builds.** The claim page: everything about a claim, the agent's decision and reasons, the agent's steps arriving live, and the sign-off a handler gives on a large payout.

- `dashboard/src/ClaimPage.tsx` shows:
  - the claim's id, status, customer, type and dates
  - the story
  - the items, with a total
  - the documents
  - the policy: plan, add-ons, trip dates and trip cost
  - the earlier claims
  - the decision
  - the steps
  - the sign-off, when the claim is waiting for one

  It refreshes the claim and its steps every 2 seconds while the page is open. (The plan first said "until the claim is decided", but the payment and the agent's last steps arrive after the decision is recorded, so polling has to continue.)
- `dashboard/src/DecisionPanel.tsx`:
  - the decision, the payout, the reason and the policy section
  - "Paid $X on <date>" or "Not paid"
  - "Signed off by <handler>" when there is a sign-off
- `dashboard/src/PolicyPanel.tsx`: the policy and the earlier claims, loaded once the claim is known.
- `dashboard/src/StepList.tsx`: numbered steps with their times.
- `dashboard/src/SignOffPanel.tsx`: a handler picker and a "Sign off and pay $1,150.00" button, shown only for `awaiting_sign_off`.
- Tests: vitest tests for each component, and `e2e/claim.spec.ts`, which stands in for the agent by calling the API directly.

**Success criteria**

- [x] `npx vitest run --root dashboard` passes, with these tests:
  - Every section renders.
  - The sign-off panel shows only when the claim is waiting for sign-off.
  - Signing off sends the chosen handler and shows the claim as decided and paid.
  - With fake timers, a new step appears on the next refresh.
- [x] `npm run check:ts` passes with coverage of at least 80%.
- [x] `npm run e2e` passes these tests:
  - **Live steps.** CLM-1004 is started and gets two steps through the API. The page shows "In progress" and both steps. A third step appears without a reload.
  - **A decision.** A decision recorded through the API shows on the page as Decided, with the payout, the reason and the policy section.
  - **Sign-off.** CLM-1002 is approved for $1,150.00 through the API. The page shows "Waiting for sign-off", and paying through the API returns `409`. Signing off as Dana Whitfield in the page shows Decided, "Paid $1,150.00" and "Signed off by Dana Whitfield".
- [x] In the browser (checked with Playwright's bundled Chromium from a script, because the Playwright MCP server needs Google Chrome):
  - A claim page from the queue shows the story, the items with their total, the documents, the policy and the earlier claims.
  - With dark mode emulated, the panels are black on `#04232E`.

## Phase 6: The pilot run and hand-off

**What it builds.** No new features. The agent works the whole queue for real, the team's view is checked in the browser, and `docs/STATUS.md` says what's built and how to run it.

The first full run found two gaps, now fixed:

- OpenRouter limits new accounts to 20 requests a minute on `gpt-6-luna`, and a `429` stopped the run at the sixth claim. The model now retries up to 10 times, with the OpenAI client's backoff.
- The crashed claim was left `in_progress`, and the command only picked up `waiting` claims. It now picks up every claim without a decision.

**Success criteria**

- [x] `npm run reset`, then `npm run agent` with the dev backend up, works all 25 claims. (It took two runs: the first stopped at the sixth claim on a `429`, which led to the fixes above. The second picked up the claim left in progress and the rest.) This makes 25 model runs on OpenRouter, at a small cost. `MODEL_NAME=openrouter/free` works too, but its daily allowance may not cover all 25.
- [x] Afterwards, `GET /api/claims` shows every claim `decided` or `awaiting_sign_off`, and none `waiting` or `in_progress`.
- [x] Every decision has a reason of two or three sentences and a policy section.
- [x] Every claim has steps.
- [x] No claim with a payout over $1,000.00 has a payment without a sign-off.
- [x] In the browser (Playwright's bundled Chromium from a script, because the Playwright MCP server needs Google Chrome), while `npm run agent -- <claim>` runs on a reset claim, the claim page moves from Waiting through In progress to a decision, with steps appearing as they happen.
- [x] In the browser, signing off one claim that is waiting for sign-off moves it to Decided and Paid.
- [x] `docs/STATUS.md` describes the backend, the agent and the dashboard, the `dev`, `agent`, `reset` and `check` commands, and the $1,000 rule.
- [x] `npm run check` passes: the Python checks, the TypeScript checks and the end-to-end tests.
