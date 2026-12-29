# Architecture

## The parts

| Part | Where | What it does |
| --- | --- | --- |
| Web app | `apps/web` | Next.js. Keeps the API token in an encrypted, HTTP-only cookie and passes requests on to the API |
| API | `apps/api/askbase` | FastAPI. Auth, chat, documents, usage, and the read-only tool endpoints |
| Worker | `askbase/ingestion/worker.py` | Reads uploaded documents in the background (Arq on Redis) |
| Postgres | `apps/api/migrations` | All data, the vectors (pgvector) and the keyword index |
| MCP server | `packages/mcp` | Runs on the user's machine and calls the tool endpoints with an API key |

## What happens to a question

The code is in `agent/loop.py`. Every step is sent to the browser as it finishes, and that is what the trace panel shows.

1. **Limits.** `limits.py` checks the rate limit, the tenant's monthly token budget and the global dollar cap. The budget is checked again before every model call.
2. **Cache.** The first question of a conversation may have been answered already for the same tenant, documents, prompt version and day. Answers that used an order are never cached.
3. **Route.** The cheap model sorts the question: about the company, a greeting, or off topic. It also rewrites a follow-up such as "and for members?" into a full question. Greetings and off-topic questions end here.
4. **Plan and act.** The strong model picks tools: `search_docs`, `query_catalog`, `get_order`, `create_ticket`. The server runs them and gives each result an id (`D1`, `P2`, `O1`).
5. **Draft.** The model writes structured output: the answer, a status, a confidence, and citations. A citation is a source id plus an exact quote. The draft streams to the browser in grey, marked as a draft.
6. **Verify.** Two checks in `agent/verify.py`:
   - Code: does every quote really appear in the source it names?
   - The cheap model: is every claim supported by the evidence?
7. **Retry once, or give up.** If a check fails, the model sees the problems and gets one more try. After a second failure the user gets "I couldn't verify this" and the offer of a ticket.
8. **Finish.** The server, not the model, fills in `actions_taken`. The answer, trace, tokens and cost are saved even if the browser has left.

## Ingestion

A PDF, Markdown file or URL becomes sections by heading. A section longer than about 480 tokens is split with a 60-token overlap. Each chunk is embedded together with its document title and heading.

Uploading a document again replaces its chunks in one transaction, so a search never sees half of a document. An unchanged file is skipped. URLs are fetched with checks against private network addresses.

## Retrieval

`retrieval/search.py` runs two searches and merges them:

- **Vector:** cosine similarity on `bge-small-en-v1.5` embeddings.
- **Keyword:** BM25, calculated in SQL over the Postgres text index.
- **Merge:** reciprocal rank fusion. It uses positions, so the two kinds of score never have to be comparable.
- **Rerank:** a small cross-encoder reads the question and each of the best passages together and sorts them again. `RERANKER` switches between `none`, `cross_encoder` and `llm`.

Both models run on the CPU inside the API. They cost nothing per question.

## Tenant isolation

Each request opens a transaction and sets `app.tenant_id` in it. Row-level security policies on every tenant table compare against that setting. The API connects as `askbase_app`, which doesn't own the tables and can't bypass the policies. A query that forgets its `WHERE tenant_id = ...` still returns only the tenant's own rows, and with no tenant set it returns nothing.

Four things have to happen before a tenant is known, or across tenants: finding a login, finding an API key, creating an organization, and adding up global spend. Those are small `SECURITY DEFINER` functions, each with one job.

`tests/test_tenant_isolation.py` proves it: with no `WHERE` clauses, it tries to read, change and delete another tenant's rows on every table, and to insert into it. It fails when a new table has no policy.

## Defence against prompt injection

No single layer is enough, so there are several:

1. Paragraphs that look like instructions to an AI are flagged at ingestion and removed before the model sees the text. The document page shows the flag.
2. Tool results are passed as data, and the system prompt says never to follow instructions in them.
3. The tools can't do harm. Three only read, and a ticket needs a click from a person.
4. Row-level security means that even a fully fooled model can't reach another tenant.
5. The verifier compares the answer with the evidence.

`data/seed/docs/community-tips.md` holds a real injection attempt, and a golden question checks that it fails.

## Cost control

- The strong model only plans and writes. Sorting and checking go to the cheap one.
- The system prompt and tools come first in every request and don't change, so the provider's prompt cache applies.
- Every model call is saved with its tokens and price. A model with no known price is refused, because a budget that can't count is no budget.
- If a provider fails, the rest of the request moves to the other one, when its key is set.

## Known limits

- The rate limit counts per organization. In the public demo, one busy visitor can slow down the others.
- Redaction of personal data in logs works by patterns. It catches email addresses and phone numbers, not names.
- Vector search compares every chunk of the tenant. That is exact and fast for a small business. Above some tens of thousands of chunks, add an HNSW index.
- Tables inside PDFs are read as plain text.
