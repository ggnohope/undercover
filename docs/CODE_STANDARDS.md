# Code standards

1. Keep it simple, do not overcomplicate. Simple means each module does one job and reads easily, not the fewest files.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.

## Review checklist

Read every diff against this list before you commit (see "Implementing" in `docs/PROCESS.md`). An item marked _(tested)_ is checked by `agent/tests/test_structure.py`, `backend/tests/test_structure.py`, ESLint or the contract tests, so `npm run check` fails when it is broken. The others need your review.

### Modules

- One responsibility per module, stated in its docstring. The layout and the direction of dependencies are in `docs/STATUS.md`.
- Dependencies point one way. A module never imports another module's helper; if two need it, it moves to the module that owns it.
- No module is called `main.py` in `agent/`; an entry point is `__main__.py`. _(tested)_
- Files stay under 300 lines and Python functions under 40; React components under 100. _(tested)_

### External services

- One client per external service, holding its base URL. Only `agent/api.py` builds a backend path or imports `httpx`. _(tested)_
- Each client raises one error type, and callers catch that type, never an error's text. _(tested)_
- The dashboard's requests and test fixtures match the backend's OpenAPI schema. _(tested: `dashboard/src/contract.test.ts`)_

### Configuration

- The environment is read once, at startup, into a settings object: only `agent/config.py` reads it in the agent. _(tested)_
- Nothing has side effects when imported: no file or database read at module level, no module-level lock or `global`. _(tested)_

### Errors and logging

- A broad `except` is allowed only at a process or harness boundary, with a comment saying why, and it logs the traceback with `logger.exception`.
- Use `logging`. `print` is for command-line output, in `agent/__main__.py` only. _(tested)_

### Domain

- Business rules live in the backend, in `claims.py` and `runs.py`. Routes only turn a request into a call and the result into a response: no conditions and no store access. _(tested)_
- SQL lives in `store.py` and `db.py` only. _(tested)_
- Statuses are enums with one transition table; only the claim rules change a claim's status. _(tested)_
- Money is integer cents in the database and `Decimal` in code, never a float. _(tested)_
- A change to the database schema is a new file in `backend/migrations/`, and a test upgrades an older database without losing a row.
- A write that checks a status runs in one `db.transaction()`, and a concurrency test proves that parallel requests cannot both succeed.

### Agents

- Instructions state the goal, what done looks like, the limits, where the knowledge lives and the output. They are not a procedure, and they do not copy the claims manual.
- A rule that must always hold is enforced in code (the backend, a validator or a tool), not asked for in the instructions.
- Tools live in `agent/tools.py`, at module level, and get their state through `context_schema` and `ToolRuntime`. _(tested)_
- The harness (`agent/harness.py`) knows nothing of UnderCover. _(tested)_
- Steps are recorded by middleware. A tool records the domain events it causes, such as a section read.

### Tests

- Dependencies are passed in: the backend client and the model are arguments, and tests build them on FastAPI's `TestClient` and a stub model.
- Tests never monkeypatch code; `monkeypatch` is for environment variables only. _(tested)_
- A bug gets a test that fails before the fix. A race gets a test that fires the requests in parallel.
