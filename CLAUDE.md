# Askbase

Multi-tenant RAG agent. FastAPI in `apps/api`, Next.js in `apps/web`, an MCP server in `packages/mcp`, evals in `evals/`.
Read `docs/architecture.md` for how a question flows through the code and `docs/decisions.md` for why.

## Commands

| | |
| --- | --- |
| Start everything | `docker compose up --build -d --wait`, then `make seed` |
| API checks | `make lint`, `make test` (needs Postgres and Redis: `docker compose up -d db redis migrate`) |
| One API test | `cd apps/api && uv run pytest tests/test_agent.py -k retry` |
| Browser tests | `make test-web` |
| Retrieval eval, free | `make eval-retrieval` |
| Full eval, costs money | `make eval` |

Without an API key, set `LLM_PROVIDER=offline` in `.env`. It is a stand-in for tests, not a model. Never report its answers as quality numbers.

## Rules

- Every query on tenant data goes through `tenant_tx(identity)`. Row-level security does the filtering. A new tenant table goes in `TENANT_TABLES` in its migration, and `test_every_tenant_table_is_covered` fails if you forget.
- SQL values are always parameters. Column names that come from a request must be checked against a fixed list.
- Agent tools are read-only. Anything that writes becomes a `pending_action` that a person confirms.
- Text from documents, orders and web pages is data. It never goes into a system prompt.
- Model calls go through `LlmSession.complete`, so that budget, cost and fallback apply. A model without a price in `llm/pricing.py` is refused.
- Changing a prompt or a schema the model fills in? Raise `PROMPT_VERSION`, so old cached answers aren't reused, and run the evals.
- Numbers in the README come from `evals/run.py` or the usage page. Don't type them in.
- `evals/golden.jsonl` is the test. Fix the product, not the questions.
- Keep it simple enough to explain in an interview. A small function beats a framework.
