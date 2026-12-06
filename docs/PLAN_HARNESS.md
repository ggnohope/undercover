# Plan: the harness for harder claims

This plan builds what `docs/HARNESS.md` asks for. The UnderCover Agent works the whole queue in one run. It plans the run as a to-do list the team can watch, hands each claim to a fresh helper, looks up the sections of the claims manual and the policy wording it needs, and recovers from failures on its own. The pilot's backend, rules and dashboard stay. The harness is built into our own agent on LangChain's `create_agent`, with no new agent framework.

It runs in six phases. Each one builds on the last, ends with every check green, and is committed on its own. `docs/PLAN.md` is the pilot's finished plan and stays as it is.

## The approach in brief

- **Two agents, one harness.** A queue agent plans the run and hands out claims. A claim agent works one claim from a clean start, as the pilot's agent does now. Both are `create_agent` with their own tools and their own instructions. The queue agent never reads claims or documents, so its context grows by one line per claim and not by a claim's worth of reading.
- **The harness enforces what must not go wrong.** The pilot keeps rules in the operations the agent calls rather than in its prompt, and the harness does the same. The cap on a run, the check for missed claims, the retry of a failed claim and the referral after a second failure all live in code. The instructions tell the agent how to work well, and the code makes sure the run ends in a safe state when it doesn't.
- **The backend stays the record.** Runs, to-do lists, failures and the sections the agent read are stored in SQLite and served through the API, so the dashboard shows them the same way it shows claims and steps.

## Decisions for review

1. **A failed claim is retried once, then referred.** When a claim agent fails before it records a decision, the claim goes back to `waiting` and the failure is counted on the claim. A second failure refers the claim with a reason that names the error, so a handler picks it up. A referral is a decision a handler already deals with, so no new claim status is needed. The backend applies this rule in one operation, `release_claim`.
2. **Claims are worked one at a time.** LangChain runs the tool calls of one model reply in parallel threads. The harness puts a lock on working a claim, so even when the queue agent hands out five claims in one reply they are worked in turn. This keeps within OpenRouter's rate limits and keeps the count against the cap exact. Parallel claims can come later.
3. **The cap counts claims, not attempts.** A run capped at five works at most five different claims. Retrying a claim that failed doesn't use up the cap.
4. **The queue agent keeps the to-do list itself.** It writes the list with `write_todos` and ticks items off with `update_todo`. The harness doesn't tick items on the agent's behalf, because the team wants to see the agent's own plan and progress. The statuses are `to_do`, `in_progress`, `done` and `left_for_handler`.
5. **Finishing is checked.** The queue agent ends a run by calling `finish_run` with its summary. The harness refuses while a waiting claim is still inside the cap, or while a claim from this run is back in the queue, and says which claims they are. If the queue agent stops, or fails, without finishing, the harness works the missed claims itself and closes the run.
6. **The documents are looked up by section.** Three tools replace `get_policy_wording`: `list_sections` gives a document's contents, `search_documents` finds the paragraphs that mention a phrase in either document, and `read_section` returns one section. The runner saves each section read on the claim, and the claim page shows them.
7. **One named claim skips the queue agent.** `npm run agent -- CLM-1001` hands the claim straight to a claim agent, with the same failure handling. It creates no run, so the queue page's to-do list is only for queue runs.
8. **A claim left in progress by a run that was stopped counts as a failure.** At the start of each queue run, the harness releases every `in_progress` claim, so a claim is never stuck.
9. **A claim that fails after its decision keeps it.** The decision stands, and if it is an approval of $1,000.00 or less that the agent didn't pay, the harness pays it. The backend already refuses a second decision and a second payment.
10. **Limits on a single claim.** Each model call times out after 120 seconds, and a claim agent stops after 60 graph steps. Either one is a failure of that claim, not of the run.

## Not in this build

- Working claims in parallel.
- A "Run" button on the dashboard. Runs start from the command line, as in the pilot.
- The queue agent's own steps on the dashboard. They are printed by `npm run agent`. Every step on a claim is still recorded on that claim.
- Scoring the agent against `data/evals/`. Nothing in this build opens that folder or `data/security/`, and the instructions are written from the policy wording and the manual alone.
- Sign-in, real payments and messages to customers, as in the pilot.

## API changes

Every operation keeps an `operation_id`, a one-line docstring and only required inputs.

| Method | Path | `operation_id` | What it does |
|---|---|---|---|
| GET | `/api/documents/{document}` | `list_sections` | The contents of `policy_wording` or `claims_manual`: each numbered section's number and title |
| GET | `/api/documents/{document}/sections/{number}` | `read_section` | One section as Markdown, from its heading to the next |
| GET | `/api/search?query=` | `search_documents` | Up to 10 paragraphs in either document that contain the query, ignoring case, each with its document and section |
| POST | `/api/claims/{claim_id}/reads` | `record_read` | Saves a section the agent read, given `document` and the section's `number` |
| POST | `/api/claims/{claim_id}/release` | `release_claim` | A claim agent failed, given `error`. Applies the rule in decision 1 |
| POST | `/api/runs` | `create_run` | Starts a run, given `cap` (at least 1) |
| GET | `/api/runs/latest` | `get_latest_run` | The latest run with its to-do list and summary, or `null` before the first run |
| PUT | `/api/runs/{run_id}/todos` | `write_todos` | Replaces the run's to-do list, given `todos`, each with `content` and `status` |
| POST | `/api/runs/{run_id}/todos/{number}` | `update_todo` | Sets one item's `status` |
| POST | `/api/runs/{run_id}/finish` | `finish_run` | Closes the run with its `summary` |
| GET | `/api/instructions/{name}` | `get_instructions` | The instructions for `queue` or `claim`, as Markdown |

These change:

- `GET /api/claims/{claim_id}` adds `failures` and `sections_read`: each section read, with its document, number, title and time.
- `GET /api/policy-wording` is removed, with the `get_policy_wording` tool.
- `GET /api/instructions` becomes `GET /api/instructions/{name}`.

**`release_claim`** returns `409` unless the claim is `in_progress`. On a first failure it moves the claim to `waiting`, sets `failures` to 1 and records the step "Failed: <error>. Back in the queue." On a second failure it records a referral with the reason "The agent failed on this claim twice, most recently with: <error>. A handler needs to decide it." and the policy section "None", moves the claim to `decided` and records the step "Failed twice. Left for a handler."

**`finish_run`** returns `409` for a run that is already finished. **`update_todo`** returns `404` for an item number the list doesn't have. A status outside the four in decision 4 is rejected with `422`.

---

## Phase 1: Document lookup and the claims manual

**What it builds.** The backend operations that let an agent find and read sections of the manual and the wording, the record of what it read, and the spec brought up to date.

- `backend/documents.py`: splits `data/policy_wording.md` and `data/claims_manual.md` at their `## ` headings into numbered sections, read once at startup. The text before section 1 is left out of the contents.
- `backend/main.py`: `list_sections`, `read_section`, `search_documents` and `record_read`. `get_claim` returns `sections_read`. (`get_policy_wording` is removed in Phase 3, with the agent's tool, so the pilot agent keeps working until then.)
- `backend/db.py`: a `reads` table (claim id, document, section, read time).
- `docs/SPEC.md`: the claims manual moves out of "Not for now". Decisions follow the policy wording and the claims manual. "What the team needs to see" adds the run's to-do list and the sections the agent read on each claim.
- Tests: `backend/tests/test_documents.py`, and the read API tests updated for the removed operation.

**Success criteria**

- [x] `uv run pytest backend -q` passes, with these tests:
  - The contents of the wording list sections 1 to 12, and those of the manual list sections 1 to 14, each as a number and a title.
  - `read_section` on the manual's section 7 starts with `## 7. Interpretation notes` and contains "Wild animals" but not `## 8.`.
  - An unknown document and an unknown section each return `404`.
  - `search_documents` for "monkey" finds the manual's section 7, and a search that matches more than 10 paragraphs returns 10.
  - A read recorded on a claim appears in `get_claim`'s `sections_read`.
  - `test_openapi.py` still passes for every operation.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] With `npm run dev:backend` running: (checked on a scratch database on port 8010, so the dev database is untouched)
  - `curl -s http://localhost:8000/api/documents/claims_manual` lists 14 sections, starting `1. Purpose and scope`.
  - `curl -s "http://localhost:8000/api/search?query=meals%20without%20receipts"` returns the manual's section 10.
- [x] `docs/SPEC.md` no longer lists the claims manual under "Not for now".
- [x] `grep -rn "evals" backend agent dashboard/src` finds nothing.

## Phase 2: Runs, to-do lists and failures in the backend

**What it builds.** The records the harness needs: runs with their cap, the to-do list of each run, and a claim's failures with the retry-then-refer rule.

- `backend/db.py`: a `runs` table (run id, cap, started, finished, summary), a `todos` table (run id, number, content, status) and a `failures` column on `claims`. An existing `undercover.db` needs `npm run reset` once, which `docs/STATUS.md` will say.
- `backend/main.py`: `create_run`, `get_latest_run`, `write_todos`, `update_todo`, `finish_run` and `release_claim`, as described under "API changes". `get_claim` returns `failures`.
- Tests: `backend/tests/test_runs.py` and `backend/tests/test_release.py`.

**Success criteria**

- [x] `uv run pytest backend -q` passes, with these tests:
  - A run is created with its cap, and a cap of 0 is rejected with `422`.
  - `get_latest_run` returns `null` before any run, then the newest run.
  - `write_todos` replaces the list and numbers it from 1. `update_todo` changes one item. An unknown item returns `404` and an unknown status `422`.
  - `finish_run` stores the summary and the time, and a second finish returns `409`.
  - `release_claim` on a claim in progress moves it to `waiting` with `failures` 1 and records the step.
  - A second `release_claim` refers the claim with the reason that names the error, moves it to `decided` and records the step.
  - `release_claim` on a claim that is waiting or decided returns `409`.
  - A claim released once can be started again and decided as usual.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] A walkthrough with `curl` (checked on a scratch database on port 8010, so the dev database is untouched):
  1. `POST /api/runs` with `{"cap": 5}` returns a run id.
  2. `PUT /api/runs/<id>/todos` with two items, then `POST /api/runs/<id>/todos/1` with `{"status": "done"}`. `GET /api/runs/latest` shows item 1 done and item 2 to do.
  3. `start` CLM-1001, then `release` it with `{"error": "Timed out"}`. The claim is `waiting` with `failures` 1.
  4. `start` and `release` it again. The claim is `decided`, referred, and its steps end "Failed twice. Left for a handler."

## Phase 3: The claim agent

**What it builds.** The pilot's agent becomes the claim agent: it looks documents up by section, records what it read, runs on the new default model, and fails safely.

- `agent/main.py`:
  - **Tools.** `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `search_documents`, `read_section`, `record_decision` and `pay_claim`.
  - **`run_claim(claim_id, thread_id)`.** It is the pilot's `run`, renamed. It loads the claim instructions from `/api/instructions/claim`, saves each successful `read_section` as a read on the claim, and stops after 60 graph steps. It returns one line built from the claim's record, such as "CLM-1001: approve $420.00 (decided)".
  - **`work_claim(claim_id)`.** It calls `run_claim` and returns its line. When `run_claim` raises, it applies decisions 1 and 9. A claim still in progress is released, and the line says whether it went back to the queue or was left for a handler. A claim decided before the failure keeps its decision, and an unpaid approval of $1,000.00 or less is paid. The line always names the error.
  - **The model.** `deepseek/deepseek-v4.1-flash` at low reasoning effort by default, with a 120-second timeout and the pilot's 10 retries. `MODEL_NAME` and `REASONING_EFFORT` still override it.
- `backend/instructions/claim.md` replaces `backend/instructions.md`. It is written from the policy wording and the manual:
  - Work the claim in the order of section 4 of the manual.
  - Find the sections you need with `list_sections` and `search_documents`, and read them with `read_section`. The wording comes first, and the manual covers what it leaves open. Search the manual whenever the facts match one of its interpretation notes, such as unattended belongings, vehicles, wild animals, waiting periods, consequential losses, adventure sports or pre-existing conditions.
  - Refer only for the reasons in section 2 of the manual, including a customer's third claim in 12 months.
  - Work out the payout as section 6 of the manual and section 10 of the wording describe, including meals without receipts from section 10 of the manual.
  - Pay approvals of $1,000.00 or less. Leave larger ones for a handler's sign-off, as section 3 of the manual says.
  - Record the decision with a reason of two or three sentences and the section of the wording it rests on, then reply in one line.
- `backend/main.py`: `get_instructions` takes the name of the instructions, and `get_policy_wording` is removed (moved here from Phase 1).
- `agent/main.py` loads `.env` without overriding the shell, as `docs/STATUS.md` already said and the backend already did, so a variable set for one command wins.
- `dashboard/src/api.ts` reads `/api/instructions/claim` until Phase 5 shows both sets.
- Tests: `agent/tests/test_agent.py` updated, every test on the stub model.

**Success criteria**

- [x] `uv run pytest agent -q` passes, with these tests:
  - Each tool reaches the right operation and returns its body, or the error as text.
  - `run_claim` on CLM-1001, with a scripted model that searches the manual, reads two sections, approves $420.00 and pays, leaves the claim decided and paid. The claim's `sections_read` lists the two sections, and its steps include every tool call.
  - `run_claim` with a scripted model that never decides refers the claim, as in the pilot.
  - `work_claim` with a model that raises a timeout puts the claim back in the queue with `failures` 1 and returns a line that names the error.
  - `work_claim` failing on the same claim a second time leaves it referred, with a line that says it is left for a handler.
  - `work_claim` with a model that approves $420.00 and then raises leaves the claim decided and paid once.
  - A model that loops past 60 steps is a failure of that claim.
  - The system prompt the stub model receives is the text of `backend/instructions/claim.md`.
  - The default model is `deepseek/deepseek-v4.1-flash` at low effort with a 120-second timeout, and `MODEL_NAME` overrides it.
- [x] `grep -rnE "open\(|data/" agent --include=*.py` finds nothing, because the agent reads only through the API.
- [x] `npm run check:python` passes with coverage of at least 80%.
- [x] `curl -i http://localhost:8000/api/policy-wording` returns `404` (a backend test checks it).
- [x] A live run with the dev backend up: `npm run reset`, then `npm run agent -- CLM-1020` (one claim, about a cent). The claim's `sections_read` includes section 7 of the manual, and the decision is recorded with a reason and a policy section. Then `npm run reset`. (Run on a scratch database on port 8010 with `MODEL_NAME` unset: approved $240.00 and paid, after searching "wild animal" and reading seven sections, including the manual's section 7.)

## Phase 4: The queue agent

**What it builds.** The agent that works the whole queue in one run: it plans a to-do list, hands each claim to a claim agent, checks that it missed nothing within its cap and writes a summary.

- `agent/queue.py`:
  - **Tools**, made for one run:
    - `list_waiting_claims`: each waiting claim's id, type, summary, amount claimed, submitted date and failures.
    - `write_todos` and `update_todo`: the run's to-do list, through the API.
    - `work_claim(claim_id)`: refuses a claim that isn't waiting, and a new claim once the run has worked as many claims as its cap. Otherwise it calls Phase 3's `work_claim` under the lock in decision 2, so each claim gets a fresh claim agent, and returns its line.
    - `finish_run(summary)`: refuses while claims are missed, as decision 5 describes, and names them. Otherwise it closes the run.
  - **`run_queue(cap, thread_id)`.** It does five things, in order:
    1. Releases every claim left `in_progress`.
    2. Creates the run with its cap.
    3. Loads the queue instructions from `/api/instructions/queue`.
    4. Runs `create_agent` with the queue tools and prints each tool call and reply.
    5. If the run is not finished when the agent stops, or when the agent fails, works the missed claims itself and closes the run with a summary that says so.
- `agent/__main__.py`:
  - `npm run agent` runs the queue, capped at the number of claims without a decision.
  - `npm run agent -- --cap 5` runs the queue capped at five claims.
  - `npm run agent -- CLM-1001` runs `work_claim` on each claim named.
- `backend/instructions/queue.md`, the queue agent's instructions:
  - List the waiting claims and choose the order to work them in, oldest submitted first unless there is a reason not to.
  - Write a to-do list with one item for each claim you will work, no more than the cap.
  - Give each claim to `work_claim` and don't read claims or documents yourself, since the claim agent starts fresh and reads what it needs.
  - After each line, update the claim's item: `done` when it is decided, `left_for_handler` when it was referred or failed twice, and back to `to_do` when it went back to the queue.
  - Try a claim that went back to the queue once more before finishing.
  - Finish with `finish_run` and a short summary for the handlers: the decisions, the claims waiting for sign-off, the referrals and anything that failed. If `finish_run` names missed claims, work them first.
- `backend/main.py`: `list_claims` adds each claim's `failures`, for `list_waiting_claims`.
- Tests: `agent/tests/test_queue.py` and `agent/tests/test_cli.py`, on stub models for both agents. The stub models move to `agent/tests/stubs.py`.

**Success criteria**

- [x] `uv run pytest agent -q` passes, with these tests on stub models:
  - **The to-do list.** A scripted queue agent writes three items and ticks them off. `GET /api/runs/latest` shows the list with every item `done`.
  - **The cap.** A run capped at 2 works two claims. A third `work_claim` is refused, and every other claim stays `waiting`.
  - **A failed claim doesn't stop the run.** With one claim agent raising, the run still works the other claims and finishes.
  - **A failed claim is tried again.** A claim whose first attempt fails goes back to the queue, and the second `work_claim` decides it. Both attempts count as one claim against the cap.
  - **A claim that fails twice is left for a handler.** The claim is referred, and the line says so.
  - **No claim is worked twice.** `work_claim` on a decided claim is refused, and the backend holds one decision and at most one payment for it.
  - **The check for missed claims.** A queue agent that calls `finish_run` after one of three claims is refused with the two missed ids. It works them and finishes.
  - **The safety net.** A queue agent that stops, or raises, without finishing leaves no claim within the cap waiting and no claim `in_progress`, and the run is closed.
  - **A stopped run.** A claim left `in_progress` before the run is released at the start, with its failure counted.
  - **Five claims in one reply.** They are worked one at a time.
  - **The instructions.** The queue agent's system prompt is the text of `backend/instructions/queue.md`.
  - **The command line.** It runs the queue uncapped, with `--cap 5`, or on named claims, with the agents stubbed.
- [x] `npm run check:python` passes with coverage of at least 80%.

## Phase 5: The dashboard

**What it builds.** The team's view of a run: the to-do list on the queue page, what the agent read on the claim page, and both sets of instructions.

- `dashboard/src/api.ts`: the `Run` and `Todo` types, `fetchLatestRun`, `failures` and `sections_read` on `Claim`, and `fetchInstructions(name)`.
- `dashboard/src/RunPanel.tsx`, on the queue page above the claims:
  - the run's start time and cap, and "Finished at <time>" when it is
  - the to-do list in order, each item with a badge: To do (Cerulean), In progress (Marigold), Done (Sea Green) and Left for a handler (Coral), with small text darkened as `docs/BRAND.md` asks
  - the summary once the run is finished
  - "No run yet." before the first run
  - a refresh every 2 seconds, so the list fills in and is ticked off while the team watches
- `dashboard/src/ReadingPanel.tsx`, on the claim page: "What the agent read", each section with its document and time, such as "Claims manual, 7. Interpretation notes", or "Nothing read yet."
- `dashboard/src/InstructionsPage.tsx`: two sections, "Running the queue" and "Working a claim", each read only.
- Tests: vitest tests for each component, and end-to-end tests that stand in for the agent by calling the API.

**Success criteria**

- [x] `npx vitest run --root dashboard` passes, with these tests:
  - The run panel shows "No run yet." for `null`, and a run's items with their badges, its cap and its summary.
  - With fake timers, an item ticked off through the API shows as Done on the next refresh.
  - The reading panel lists the sections read, or "Nothing read yet."
  - The instructions page shows both sets of instructions.
- [x] `npm run check:ts` passes: Prettier, ESLint, tsc, and vitest with coverage of at least 80%.
- [x] `npm run e2e` passes these tests:
  - **The to-do list.** A run is created and given three items through the API. The queue page shows them as To do. An item set to done through the API shows as Done without a reload.
  - **What the agent read.** Two reads recorded on CLM-1006 through the API show on its claim page.
  - **The instructions.** Both headings and both sets of instructions show, with no text box.
  - The pilot's tests still pass.
- [x] In the browser (Playwright's bundled Chromium from a script, as in the pilot, because the Playwright MCP server needs Google Chrome), against a scratch backend on port 8010 with a run, a to-do list and two reads:
  - The queue page shows the run panel above the claims, in light and in dark mode.
  - The claim page shows the reading panel beside the steps.
  - Nothing in the console is an error.

## Phase 6: A trial run and hand-off

**What it builds.** No new features. A capped run on the default model, the team's view checked in the browser while it runs, and the docs brought up to date.

**Success criteria**

- [x] `npm run reset`, then `npm run agent -- --cap 5` with the dev backend up, works five claims on `deepseek/deepseek-v4.1-flash` (a few cents on OpenRouter). The command prints the queue agent's plan, a line for each claim and the summary. (Run with `MODEL_NAME=` and `REASONING_EFFORT=` set empty in the shell, because `.env` names another model. It worked CLM-1001, CLM-1008, CLM-1011, CLM-1018 and CLM-1010, and `finish_run` was accepted on the first try.)
- [x] Afterwards:
  - `GET /api/claims` shows five claims `decided` or `awaiting_sign_off`, twenty `waiting` and none `in_progress`.
  - `GET /api/runs/latest` shows five to-do items, each `done` or `left_for_handler`, a finish time and a summary.
  - Each of the five claims has steps and at least one section read, and each decision has a reason of two or three sentences and a policy section. (Each had 33 to 55 steps and 9 to 12 sections read. The reasons on CLM-1008 and CLM-1011 ran to four sentences, adding the sign-off note. `backend/instructions/claim.md` now caps the reason at three and leaves that note out; a rerun of those two claims on a scratch backend on port 8010 gave three sentences each.)
  - No payout over $1,000.00 is paid without a sign-off.
- [x] In the browser, while a second `npm run reset` and `npm run agent -- --cap 5` run, the queue page's to-do list fills in and is ticked off, and a claim's page shows its steps and the sections the agent read as they arrive. Then `npm run reset`. (Checked during the first run instead of a second one, to pay for one run only: screenshots taken every few seconds show the to-do list filling in and being ticked off, and CLM-1001's page, opened during the run once it was decided, showing its steps and the sections read, with no console errors. Steps and reads arriving on an open claim page are covered by the end-to-end tests.. The dev database keeps the trial run for the team to look at; `npm run reset` clears it.)
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is:
  - the queue agent and the claim agent, and the new default model
  - the commands `npm run agent`, `npm run agent -- --cap 5` and `npm run agent -- CLM-1001`
  - the retry-then-refer rule, the cap and the check for missed claims
  - the `npm run reset` needed once for the new tables
- [x] `grep -rn "evals" backend agent dashboard/src` finds nothing.
- [x] `npm run check` passes: the Python checks, the TypeScript checks and the end-to-end tests. (90 pytest tests at 99% coverage, 31 vitest tests at 100% of statements, 8 end-to-end tests.)
