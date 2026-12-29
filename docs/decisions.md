# Decisions

What was chosen, what was rejected, and what it costs.

## Hybrid search instead of only vectors
Customers type product codes, order numbers and brand names. Vectors blur those, and keywords match them exactly. Keywords in turn miss "send back" when the document says "return".
**What the eval says:** on this small set, plain fusion was not better than vectors alone. It had the same hit@5 and a lower MRR. The gain came from adding the reranker on top. The table in the README shows it.

## A cross-encoder reranker on the CPU
It gave the best results of the four setups. It costs about 85 ms per search and no money.
**Rejected:** a rerank API (one more vendor and bill), and the LLM as the default reranker (slower, and paid per question). The LLM version is still there as a switch.

## BM25 in SQL instead of `ts_rank`
`ts_rank` doesn't know which words are rare, so "return" counts as much as "carabiner". BM25 does.
**Rejected:** Elasticsearch, or a Postgres extension that most hosts don't offer.

## Exact vector search, no index
Every search is limited to one tenant. An approximate index searches all tenants first and filters after, which can lose results. With a few thousand chunks per tenant, an exact scan takes milliseconds.
**Change it when** a tenant passes some tens of thousands of chunks.

## Sections as chunks
Text is cut at headings, not at a fixed length. The chunks are shorter than the 500-token target, 45 tokens on average in the demo, because the documents have short sections. In return, a citation points at the paragraph that matters.

## Verify, then answer
A confident wrong answer about a refund costs a shop more than a slow one. The quote check is plain code and can't be talked out of its result. The claim check is a cheap model.
**Cost:** one more model call and a wait before the answer is final. The draft is visible meanwhile, marked as a draft.

## Two models
Sorting a question and checking a claim are small jobs, so they go to a cheap model. Planning and writing go to a strong one. The names are settings, so an upgrade is one line followed by an eval run.

## The agent loop is our own code
It is one file on top of the providers' official SDKs.
**Rejected:** LangChain and hosted agent services. The parts that matter here are the verify step, the budget check before each call and the trace. They would have meant working around a framework.

## Actions need a person
`create_ticket` prepares a ticket. Only a click creates it. The MCP server leaves the tool out, because another client can't promise that a person confirmed it.

## Security in the database, not only in the code
Filters in application code work until someone forgets one. See [tenant isolation](architecture.md#tenant-isolation).
**Cost:** every request sets the tenant in a transaction, and login needs special functions.

## Auth.js for sessions, the API for users
Users, passwords and roles live in the API's own database. Auth.js holds the web session in an encrypted cookie. The role is read from the database on each request, so removing a member works at once.
**Rejected:** Supabase Auth. It would tie local development and the tests to one more service.

## Structured output, and the server has the last word
The model fills in a schema. The server resolves the citations and fills in `actions_taken`, cost and model by itself. The model can't claim an action that didn't happen.

## A stand-in for tests
`LLM_PROVIDER=offline` quotes the best passage without any AI. The browser tests are free and give the same result every time. The eval runner refuses to score it, and the UI says that no model is connected.
