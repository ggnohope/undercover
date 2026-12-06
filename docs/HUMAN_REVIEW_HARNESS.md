# Review: the agent harness

**Scope.** `agent/`, `backend/`, `dashboard/src/` and `backend/instructions/` at commit `a387353` (branch `week1day5-ggnohope`), after the harness from `docs/PLAN_HARNESS.md`.
**Verdict.** Changes requested. Not mergeable.
**The bar.** UnderCover is moving from a pilot to production. Code must be ready for a pull request: a senior engineer new to the repo should understand each module in a few minutes, change one concern without touching others, and trust that the checks catch regressions.

The harness works. The trial run behaved, and `npm run check` is green with 99% coverage. That is the problem this review is about: every check was behavioral, so nothing caught that the structure is not production quality. The findings below are verified against the code, with file and line references. Fix them, prove each one with its "Done when" check, and change the process so it does not happen again.

## How to read the findings

- **Blocker**: fix before merge.
- **Major**: fix in this change.
- **Minor**: fix now, or record it in `docs/STATUS.md` as a follow-up with a reason.

Each finding gives the evidence, why it matters, the change required and a check that proves it is done. Where you disagree with a finding, say so with evidence rather than working around it.

## Agent

### A1. Backend access is scattered across the agent (Blocker)

**Evidence.**

- 25 hard-coded `/api/...` paths: 16 in `agent/main.py`, 8 in `agent/queue.py` and 1 in `agent/__main__.py`.
- Three error conventions for the same backend:
  - `call()` (`agent/main.py:47`) returns errors as text.
  - `request(...).raise_for_status()` raises.
  - `saved()` (`agent/queue.py:119`) reshapes errors a third way.
- `agent/queue.py:13` and `agent/__main__.py:12` import `request` from `agent.main`, so the module that defines tools is also the HTTP client.
- `backend()` (`agent/main.py:34`) opens a new `httpx.Client` for every request.
- `search_documents` builds its query string by hand with `quote()` instead of `params=`.

**Why it matters.** Renaming an endpoint means hunting through three files. Each caller decides on its own whether a 409 is an exception or text for the model. Tests reach the backend by monkeypatching `main.backend` (`agent/tests/conftest.py:13`).

**Required.**

- Add `agent/api.py`, the only module that knows the backend exists. It holds:
  - the base URL and one `httpx.Client`
  - one typed method per operation the agent uses (`get_claim`, `start_claim`, `record_step`, `release_claim`, `create_run`, `write_todos` and the rest)
  - one error type, `BackendError(status, detail)`
- Turning a `BackendError` into text the model can read happens in one place, in the tool layer.
- The client is passed in (see A3), not imported as a global.

**Done when.**

- `grep -rnE '"/api|f"/api' agent --include=*.py` matches only `agent/api.py`.
- `grep -rn "import httpx" agent` matches only `agent/api.py`.
- No test monkeypatches the HTTP client: tests build a client on FastAPI's `TestClient` and pass it in.

### A2. Module boundaries and dependency direction (Blocker)

**Evidence.**

- `agent/main.py` (292 lines) has eight jobs:
  - loading configuration
  - the HTTP client
  - the claim tools
  - the model factory
  - formatting messages as steps
  - formatting the outcome line
  - the claim run loop
  - recovery after a failure
- `agent/queue.py:13` imports five names from it (`describe`, `get`, `model`, `request` and `work_claim`). The name `main` says nothing about any of these jobs.

**Required.** Use this module map, with dependencies pointing one way only:

```
agent/
  __main__.py   CLI only: parse arguments, build settings and client, call workflow
  config.py     settings read from the environment once, at startup
  api.py        the backend client (A1)
  tools.py      every tool of both agents, using ToolRuntime[RunContext] (A3)
  harness.py    generic agent running: build, stream, middleware, step limit,
                failure capture. No UnderCover vocabulary.
  workflow.py   UnderCover's use of the harness: work one claim, run the queue
```

The allowed direction is `__main__` → `workflow` → `harness` and `tools` → `api` and `config`. Nothing imports `__main__`, and `api` imports nothing from `agent`.

**Done when.**

- No module imports a name that another module does not mean to expose.
- `grep -niE "claim|policy|undercover|queue" agent/harness.py` finds nothing.
- No module is called `main.py`.

### A3. The harness is spread out and mixed with domain rules (Blocker)

**Evidence.**

- The tools of the queue agent are closures inside `queue_tools(run)` (`agent/queue.py:127-169`), so that they can capture the run.
- The stream loop is written twice: `agent/main.py:234-243` and `agent/queue.py:189-207`.
- Steps and section reads are recorded by watching the stream:
  - `record()` (`agent/main.py:202-226`) keeps a `reads` dict keyed by tool call id.
  - It decides that a read failed with `message.text.startswith("Error")`.
- `run_queue` (`agent/queue.py:177-222`) does six jobs in 46 lines:
  - releases stopped claims
  - creates the run
  - loads the instructions
  - builds the agent
  - streams and prints
  - runs the safety net
- Business rules live in the harness:
  - `run_claim` refers a claim that ends without a decision, with a hard-coded decision payload (`agent/main.py:245-255`).
  - `recover` pays an approved claim that is still unpaid (`agent/main.py:273-280`).
  - The cap and the list of claims worked are kept in memory in `Run.worked` (`agent/queue.py:73`).

**Why it matters.**

- A reader cannot see where the general agent machinery ends and UnderCover begins.
- Matching on `"Error"` breaks as soon as a tool's wording changes.
- Any rule that lives only in the memory of one process is lost if that process dies.

**Required.**

- **State through LangChain.**
  - Define a `RunContext` dataclass, holding the API client and the run's ids.
  - Pass it with `create_agent(..., context_schema=RunContext)` and `agent.stream(..., context=RunContext(...))`.
  - Every tool takes `runtime: ToolRuntime[RunContext]`.
  - Both agents' tools then sit together in `tools.py`, as module-level functions.
- **Recording through middleware.**
  - A `wrap_tool_call` middleware records each tool call and its result as a step. It records a section read when `read_section` succeeds, which it knows because the call did not raise.
  - An `after_model` middleware records the model's text.
  - The `reads` dict goes away. Both hooks are in the installed `langchain` 1.4.2.
- **One function, `harness.run_agent(...)`,** is used by both agents. With it, `run_queue` should fit in about 20 lines.
- **Claim state rules move to the backend,** which already owns the retry-then-refer rule:
  - The harness reports "the agent stopped, here is the error".
  - The backend decides what that means for the claim: refer it, release it, or pay an approval that was left unpaid.
  - The run's cap is enforced by the backend against the stored run, not by a list in memory.

**Done when.**

- No `@tool` is defined inside a function body.
- Nothing matches on `"Error"` text.
- The agent holds no claim or run state beyond the ids in `RunContext`.
- The cap and missed-claim tests still pass, against the backend.

### A4. The instructions are scripts, not goals (Major)

**Evidence.**

- `backend/instructions/claim.md` (58 lines):
  - an eight-step procedure, "How to work a claim" (lines 16-27)
  - a four-step payout calculation copied from section 6 of the claims manual (lines 39-48)
- `backend/instructions/queue.md` (31 lines): a seven-step procedure (lines 5-16) that names the to-do status to set after each kind of outcome.
- Rules are added to the prompt after each failure. Commit `a387353` added "Never more than three" to fix the length of the reasons.

**Why it matters.**

- An agent given a script has no room to use judgment. If the steps are fixed, they belong in code.
- Copying the manual into the prompt creates a second source of truth, which drifts from the first.
- Every rule added to the prompt makes it longer and more brittle.

**Required.** Rewrite each set of instructions as:

- the goal
- what "done" looks like
- the hard limits
- where the knowledge lives (the wording and the manual, reached through the tools)
- the shape of the output

Anything that must always happen is enforced in code and taken out of the prompt: to-do statuses, the cap, the check for missed claims and the reason length. The prompt does not restate the manual; the agent looks it up.

**Done when.**

- Neither file has a numbered procedure, and each is under about 25 lines.
- No passage duplicates `data/claims_manual.md`.
- A capped trial run on the same five claims as the Phase 6 trial meets the Phase 6 criteria. Record any decision that changes, with the reason, in `docs/STATUS.md`. Until the evaluation build exists, this comparison is the only guard against regressions from the rewrite.

### A5. Configuration and import-time side effects (Major)

**Evidence.**

- `load_dotenv()` runs when `agent/main.py` is imported (line 18).
- Settings are scattered as constants: `BACKEND_URL`, `TIMEOUT_SECONDS`, `MAX_RETRIES` and `STEP_LIMIT` in `main.py`, and the magic formula `10 * cap + 50` in `queue.py:172`.
- `model()` reads the environment on every call.

**Required.** Build one `Settings` object (a frozen dataclass is enough; no new dependency) once in `__main__`, and pass it down. No module reads the environment when it is imported. Name the step-limit formula and give the reason for it.

**Done when.** `grep -rn "os.getenv\|os.environ\|load_dotenv" agent --include=*.py` matches only `agent/config.py`.

### A6. Logging and error reporting (Major)

**Evidence.**

- Eight `print()` calls in `queue.py` and `__main__.py`.
- On a failure, the exception is cut to `type: message` and 200 characters (`agent/main.py:262`), and the traceback is lost.
- There are two broad `except Exception` blocks (`agent/main.py:291` and `agent/queue.py:209`).

**Required.**

- Use the `logging` module. `print` stays only for the CLI's own output.
- A broad `except` is allowed only at the harness boundary. There it logs with `logger.exception` and has a comment saying why it is broad.
- The short message stays for the claim's step and the run summary.

**Done when.** No `print(` outside `agent/__main__.py`, and each failure test checks that a traceback is logged.

### A7. A module-wide lock for sequential work (Minor)

**Evidence.** `LOCK = threading.Lock()` (`agent/queue.py:17`) holds back the parallel tool calls LangChain makes, so that claims run one at a time.

**Required.** Put "one claim at a time" where a reader will find it, and pick one way:

- turn off parallel tool calls for the queue agent's model, or
- keep the lock in `RunContext`

**Done when.** No mutable global state in `agent/`.

### A8. Naming and duplication (Minor)

**Evidence.**

- Generic names: `get()`, `call()`, `record()`, `saved()`, `describe()`.
- `money()` is written twice, in `agent/main.py:181` and `backend/main.py:46`.

**Required.** Names say what the function does, such as `fetch_claim` or `format_step`. Keep one formatter per package.

## Backend

### B1. `backend/main.py` does everything (Major)

**Evidence.**

- The file has 552 lines. It holds the app setup, eleven Pydantic schemas (lines 258-331), 24 SQL `execute` calls written inside the route functions, and the domain rules:
  - the $1,000 rule (lines 388-392 and 419-423)
  - retry-then-refer (lines 447-480)
  - checks that a decision is valid (lines 383-386)
- Helpers raise `HTTPException` from the data layer (`find()` at line 38 and `section()` at line 56).

**Required.**

- Split the file by responsibility:
  - `schemas.py`
  - `store.py`, with the SQL only
  - `claims.py`, with the domain rules and status changes, raising domain errors
  - thin routes, which only turn HTTP into calls and back
- One exception handler turns domain errors into 404 or 409.

**Done when.** The route module contains no SQL and no business conditions, and the domain functions can be tested without HTTP.

### B2. Claim status is stringly typed (Major)

**Evidence.**

- Status names appear as 14 string literals across `backend/main.py` and `backend/db.py`.
- `set_status` is called from 6 places.
- Each route repeats its own status check (lines 338, 394, 434 and 453).

**Required.** Add a `ClaimStatus` `StrEnum` and one table of the allowed transitions, enforced by a single function.

**Done when.** The allowed transitions can be read in one place, and a table-driven test covers every transition, allowed or refused.

### B3. Money is stored and compared as floats (Major)

**Evidence.**

- `payout REAL` and `amount REAL` (`backend/db.py:36` and `backend/db.py:61`).
- `float` fields in the API schemas.
- Payments are compared with `round(x, 2) != round(y, 2)` (`backend/main.py:415`).

**Why it matters.** Floats are not exact for money. An insurance payout system must not depend on rounding to compare amounts.

**Required.** Store integer cents. Use `Decimal` or cents at the API boundary. This changes the contract for the agent and the dashboard, so land it as its own commit across all three components.

**Done when.**

- No money column is `REAL`.
- No money field is a `float`.
- Tests cover amounts such as $0.10 + $0.20 and $1,000.00 against $1,000.01.

### B4. Status checks are not atomic (Major; plausible, not yet reproduced)

**Evidence.**

- `record_decision`, `release_claim`, `pay_claim` and `sign_off_claim` each read the status with one statement, then write with another.
- FastAPI runs these sync routes in a thread pool.
- Two requests at once can both pass the check. Two things then stop the second request, and both end in a 500 instead of a 409:
  - SQLite's locking ("database is locked")
  - the primary key on `payments`, which raises `IntegrityError`

**Required.**

- Write a test first: two concurrent payment or sign-off requests for one claim should give one 200 and one 409.
- If it fails, guard each transition with a conditional `UPDATE ... WHERE status = ?` and check the rowcount, or use `BEGIN IMMEDIATE`.
- Turn an `IntegrityError` into a 409.

### B5. No migrations: a schema change deletes the data (Major)

**Evidence.** `docs/STATUS.md` tells users to run `npm run reset` for the harness's new tables and column, and that deletes every record.

**Required.** Add a small versioned migration step, run at startup: `PRAGMA user_version` and ordered SQL scripts are enough. `npm run reset` stays a development command.

**Done when.** A test upgrades a database at the pilot's schema to the current one without losing a row.

### B6. Data loaded at import (Minor)

**Evidence.**

- `plans.json` is read twice when the module is imported (`backend/main.py:17-18`), along with `handlers.json` and `company.json`.
- The documents are split when the module is imported.

**Required.** Load the data once, in `lifespan` or through a cached loader, so that tests and settings control where it comes from.

## Dashboard

The dashboard is in good shape, and it is the model the agent should follow:

- every request goes through `dashboard/src/api.ts` and one `send` helper
- polling lives in one hook, `usePolled`
- TypeScript is strict and nothing is `any`

There are two minor findings.

### D1. The API types are copied by hand (Minor)

**Evidence.** The interfaces in `api.ts` mirror the backend's Pydantic models, and `fetchInstructions(name: "queue" | "claim")` mirrors the backend's files. Only the end-to-end tests would catch a drift. B3 changes this contract.

**Required.** Choose one, and record the choice:

- generate the types from FastAPI's `/openapi.json` with `openapi-typescript` (one dev dependency, which needs approval), or
- add a contract test

### D2. The polling intervals are inconsistent (Minor)

**Evidence.**

- `EVERY_2_SECONDS` is a named constant in `ClaimPage.tsx:12`.
- `RunPanel.tsx:7` uses the literal `2000`.
- `QueuePage.tsx:16` uses the literal `5000`.

**Required.** Use named constants in one place.

## Blocking production, but out of scope here

These need a product decision. Do not build them in this change, but list them in `docs/STATUS.md`.

- **Authentication.** `docs/SPEC.md` says there is no sign-in, but today anyone who can reach the API can record decisions and pay claims. Sign-off trusts whatever `handler_id` it is sent.
- **Evaluation.** The agent's accuracy is not measured against `data/evals/`, so a change to the instructions (A4) cannot be validated objectively until that build exists.
- **Payments.** Real payments will need idempotency keys and an audit trail.

## Root cause: how this passed

This is the reviewer's diagnosis. Confirm it, and add your own findings.

1. **No design review.** `docs/PROCESS.md` goes from building a phase to checking its criteria to committing. Nobody reads the diff for structure, and the implementer grades its own work.
2. **Behavioral criteria only.** Every success criterion was a test, an API response or a live run. None checked the structure, so 99% coverage and green checks said nothing about design.
3. **Standards with nothing on structure.** `docs/CODE_STANDARDS.md` has six rules, and none covers:
   - module boundaries
   - external clients
   - configuration
   - logging
   - error policy
   - prompt design

   "Keep it simple" was read as "the fewest files".

4. **No refactoring step.** Each phase added code to the files that already existed. `queue.py` imports from `main.py` because that is where the code was.
5. **No architecture in the plan.** The plan named files per phase, but it never set out a module map or the direction of dependencies.
6. **Prompt patches instead of code.** Failures in the agent's behavior were fixed by adding rules to the prompt, without asking whether code should enforce them.

## Process changes (in the same change)

**`docs/PROCESS.md` must add:**

- **An architecture section in every plan.** It gives a module map, one line of responsibility per module, and the allowed dependency direction. It is reviewed before any code.
- **Structural success criteria next to the behavioral ones,** written as checks that can be run, such as the `grep` checks in this review.
- **A self-review step at the end of each phase.** Read `git diff` against the checklist in `docs/CODE_STANDARDS.md`, and note the result in the plan: one line per item, or "n/a".
- **A refactoring trigger.** A file over about 300 lines, a function over about 40, or a second module importing another module's helper means refactoring before the next phase.
- **A rule for agent failures.** Before editing a prompt, ask whether code should enforce the behavior. Verify every prompt change with a capped trial run.

**`docs/CODE_STANDARDS.md` must add a checklist, each item checkable in a review:**

- **Modules.** One responsibility per module, dependencies in one direction, and no importing another module's internals.
- **External services.** One client per external service, holding its base URL. No URL or path literals outside it, and one error type per client.
- **Configuration.** The environment is read once, at startup, into a settings object. Nothing has side effects when imported.
- **Errors and logging.**
  - A broad `except` is allowed only at a process or harness boundary, and logs the traceback.
  - Use `logging`; `print` is for CLI output only.
- **Domain.**
  - Business rules live in the backend.
  - Statuses are enums with one transition table.
  - Money is integer cents or `Decimal`, never a float.
  - The schema changes through migrations.
- **Agents.**
  - Instructions state the goal, what done looks like, the limits, where the knowledge lives and the output. They are not a procedure.
  - Invariants are enforced in code.
  - Tools live in one module and get state through `context_schema` and `ToolRuntime`.
  - Steps and reads are recorded with middleware.
- **Tests.** Dependencies are passed in. Tests do not monkeypatch a module's internals.

**`docs/STATUS.md` must record:**

- this review
- the new module layout
- the migration command
- the follow-ups left open from this review
- the out-of-scope blockers listed above

## Order of work

Make each step its own commit. Each commit leaves `npm run check` green and can be reviewed on its own. If this goes up as pull requests, split them where the groups below divide.

1. **Agent structure, no change in behavior** (A1, A2, A3 apart from the backend moves, A5, A6, A7, A8). The existing agent tests pass unchanged, apart from how they build the client and the model.
2. **Claim state rules into the backend** (the backend half of A3, then B1, B2, B4 and B6).
3. **Contract changes** (B3 money, B5 migrations, D1 types), across all three components.
4. **Instructions** (A4), with the capped trial run and its comparison.
5. **Dashboard minor fixes** (D2) and **documentation** (the process changes above).

## Acceptance

The outcome of each finding, the deviations from this review and the trial comparison are in `docs/STATUS.md` ("Harness review" and "Trial runs").

- [x] Every finding is answered: fixed, deferred with a reason in `docs/STATUS.md`, or disputed with evidence.
- [x] Every "Done when" check above passes, and the output of the `grep` checks is pasted into the report.
- [x] `npm run check` passes with no lowered threshold, no rule turned off and no excluded file. Coverage stays at 80% or more.
- [x] A capped trial run (`npm run reset`, then `npm run agent -- --cap 5`) meets the Phase 6 criteria in `docs/PLAN_HARNESS.md`.
- [x] `docs/PROCESS.md`, `docs/CODE_STANDARDS.md` and `docs/STATUS.md` are updated as above.
- [x] The report explains how each process change would have caught these findings.
