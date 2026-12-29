# Askbase

**An AI agent that answers from a company's own documents, products and orders, and shows the line each answer came from.** It checks every draft against its sources before calling it an answer. When it can't find something it says "I don't know" and offers to open a ticket. Several organizations share one database, and Postgres itself keeps them apart.

<!-- After deploying, put the demo link here, and the walkthrough video link under it. -->
**Live demo:** not deployed yet. Until then it runs locally with [three commands](#quick-start).

![Asking a question, reading the source, opening the trace](docs/demo.gif)

*Recorded without an AI key: a stand-in quotes the best passage instead of writing an answer, and the page says so.*

## What it does

- **Answers with proof.** Every citation is an exact quote, and the app marks it in the original document.
- **Checks itself.** Code confirms that each quote exists. A second model checks each claim. A draft that fails gets one retry, then "I couldn't verify this".
- **Uses live data.** It searches documents, filters a 500-product catalog and looks up orders.
- **Asks before acting.** It can prepare a support ticket. Only a click creates it.
- **Shows its work.** Each answer has a trace with every step, tool call, token count, time and cost.
- **Stays in budget.** There is a rate limit, a monthly token budget for each organization and a dollar cap for everything.
- **Works in other AI apps.** An [MCP server](packages/mcp) offers the same data to Claude Desktop, Claude Code and Cursor.

The demo company, Trailhead Supply, is an outdoor shop that doesn't exist. All of its documents, products and orders are made up.

## How it works

```mermaid
flowchart LR
  subgraph clients [Clients]
    web[Web app<br/>Next.js]
    mcp[MCP server<br/>askbase-mcp]
  end
  subgraph api [API, FastAPI]
    limits[Limits<br/>and cache] --> route[Sort the question<br/>cheap model]
    route --> plan[Plan and write<br/>strong model]
    plan <--> tools[Tools<br/>docs, catalog, orders, ticket]
    plan --> verify{Verify<br/>quotes and claims}
    verify -- failed, retry once --> plan
  end
  web --> limits
  mcp -- read-only --> tools
  verify -- answer, sources, trace --> web
  tools --> search[Vector + BM25<br/>fusion, reranker]
  search --> db[(Postgres, pgvector<br/>row-level security)]
  tools --> db
  web -- upload --> queue[(Redis queue)] --> worker[Worker<br/>parse, chunk, embed] --> db
```

[docs/architecture.md](docs/architecture.md) follows one question through the code.

## Evals

60 questions with known answers: typos, trick questions, questions with no answer, order lookups and an injection attempt that is hidden in a document. Every number below was written by `evals/run.py`.

<!-- eval:start -->
**Answers**

*Not measured yet. These scores need an API key: `make eval` fills in this table. Until then there are no numbers here on purpose.*

**Retrieval ablation**

| Setup | hit@5 | recall@5 | MRR | Median time |
| --- | --- | --- | --- | --- |
| Vector only | 88.0% | 88.0% | 0.841 | 10 ms |
| Keyword only (BM25) | 82.0% | 82.0% | 0.715 | 3 ms |
| Hybrid | 88.0% | 88.0% | 0.815 | 14 ms |
| Hybrid + rerank | 90.0% | 90.0% | 0.886 | 98 ms |

50 questions that need a document, searched over 127 sections, on 2026-12-29.
<!-- eval:end -->

A pull request that touches prompts, retrieval or the documents runs this suite. It fails when faithfulness is below 90% or hit@5 is below 85%. The misses are listed in [evals/report.md](evals/report.md).

## Decisions and trade-offs

- **Hybrid search, plus a reranker.** Vectors find meaning and keywords find product codes. In this set, merging the two didn't beat vectors alone. Adding the reranker did.
- **Verify, then answer.** It costs one more model call and some waiting. A wrong answer about a refund costs more.
- **A cheap and a strong model.** The strong one plans and writes. Sorting and checking go to the cheap one.
- **Isolation in the database.** The app's database role can't skip row-level security. A forgotten filter returns nothing extra.
- **No agent framework.** The loop is one readable file, so the budget check and the verify step sit where they belong.

What was rejected and why is in [docs/decisions.md](docs/decisions.md).

## Cost and speed

Not measured yet for full answers, because no AI key has been connected. The usage page shows cost per day, tokens, p50 and p95 answer times, and how often the answer was "I don't know". Search and reranking run on the CPU and cost nothing per question.

![Usage page](docs/usage.png)

## Quick start

You need Docker.

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY, or set LLM_PROVIDER=offline to look around
docker compose up --build -d --wait
make seed                     # loads the demo company
```

Open <http://localhost:3000> and press **Open the demo**. To manage documents and people, sign in as `owner@trailhead.example` with the password `trailhead-owner`.

To run the evals, install [uv](https://docs.astral.sh/uv/) and run `make models` once. Then:

```bash
make eval-retrieval           # free, takes seconds
make eval                     # all 60 questions through the real models, costs money
```

## Use it from Claude Desktop or Cursor

Create a key under **Admin > API keys**, run `npm ci` in `packages/mcp`, and add this to `claude_desktop_config.json` or `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "askbase": {
      "command": "node",
      "args": ["/path/to/askbase/packages/mcp/dist/index.js"],
      "env": {
        "ASKBASE_API_URL": "http://localhost:8000",
        "ASKBASE_API_KEY": "ask_..."
      }
    }
  }
}
```

Then ask: "Use askbase to find a 2-person tent under $300 that's in stock."

## Project layout

```
apps/web        Next.js app and Playwright tests (desktop and phone)
apps/api        FastAPI, agent, retrieval, worker, migrations, tests
packages/mcp    MCP server
evals           golden questions, runner, report
data/seed       the made-up company
docs            architecture, decisions, deployment
.claude/skills  how to add a tool, run the evals and release
```

CI runs linting, type checks, the tests, the tenant isolation proof, the browser tests against the Docker stack, and a secret scan. To put it online, follow [docs/deploy.md](docs/deploy.md).

## License

[MIT](LICENSE)
