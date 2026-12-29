.PHONY: setup models up down migrate seed seed-local data api worker web test test-web lint eval eval-retrieval screenshots

API := cd apps/api && uv run

setup:            ## install python and node dependencies
	cd apps/api && uv sync
	cd apps/web && npm ci
	cd packages/mcp && npm ci

models:           ## download the embedding and reranking models (about 60 MB)
	$(API) python -m askbase.fetch_models

up:               ## start everything in Docker
	docker compose up --build -d

down:
	docker compose down

migrate:
	$(API) alembic upgrade head

seed:             ## load the synthetic Trailhead Supply tenant (stack running in Docker)
	docker compose exec api python -m askbase.seed

seed-local:       ## the same, for a database you run yourself
	$(API) python -m askbase.seed

data:             ## regenerate the synthetic catalog, orders and PDF
	$(API) python ../../data/seed/generate.py

api:
	$(API) uvicorn askbase.main:app --reload --port 8000

worker:
	$(API) arq askbase.ingestion.worker.WorkerSettings

web:
	cd apps/web && npm run dev

test:
	$(API) pytest -q

test-web:         ## browser tests against the running Docker stack
	cd apps/web && STACK_IS_RUNNING=1 npm run test:e2e

lint:
	$(API) ruff check . ../../evals ../../data
	$(API) ruff format --check . ../../evals ../../data
	$(API) mypy askbase
	cd apps/web && npm run lint && npm run typecheck
	cd packages/mcp && npm run typecheck

eval:             ## full eval: retrieval ablation plus LLM-judged answers (needs an API key)
	$(API) python ../../evals/run.py --answers

eval-retrieval:   ## retrieval metrics only, no API key needed
	$(API) python ../../evals/run.py

screenshots:      ## retake the pictures in docs/ from the running stack (needs ffmpeg)
	cd apps/web && node scripts/capture.mjs
