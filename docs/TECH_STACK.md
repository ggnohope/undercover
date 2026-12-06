# Tech stack

- `backend/`: FastAPI and SQLite. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain's `create_agent` on OpenRouter, in two parts. The queue agent (`run_queue(cap, thread_id)` in `agent/queue.py`) plans a run, keeps its to-do list and hands each claim to a claim agent. The claim agent (`run_claim(claim_id, thread_id)` in `agent/main.py`) starts fresh on each claim and decides it. Both reach claims, documents and their instructions only through the backend's API. They use `deepseek/deepseek-v4.1-flash` at low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
