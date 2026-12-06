# Tech stack

- `backend/`: FastAPI and SQLite, with versioned migrations in `backend/migrations/`. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain's `create_agent` on OpenRouter, in two parts. The queue agent (`run_queue(api, model, cap, work)` in `agent/workflow.py`) plans a run and hands each claim to a claim agent. The claim agent (`decide_claim(api, model, claim_id)` in `agent/workflow.py`) starts fresh on each claim and decides it. `agent/harness.py` runs any agent to the end, `agent/tools.py` holds the tools, `agent/api.py` is the one client of the backend's API and `agent/config.py` reads the settings. `npm run agent` (`agent/__main__.py`) is the entry point. Both agents reach claims, documents and their instructions only through the backend's API. They use `deepseek/deepseek-v4.1-flash` at low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript, checked against the backend's OpenAPI schema by a contract test.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
