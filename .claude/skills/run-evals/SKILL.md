---
name: run-evals
description: Run and read the Askbase evals. Use after changing prompts, retrieval, chunking, tools or models, or when someone asks how good the answers are.
---

# Run the evals

1. Start the databases: `docker compose up -d db redis migrate`. Get the models once with `make models`.
2. **Retrieval first.** `make eval-retrieval` is free and takes seconds. It compares vector, keyword, hybrid, and hybrid + rerank. If hit@5 fell, stop and fix that. No prompt can answer from a passage that was never found.
3. **Then answers.** `make eval` runs all 60 questions through the real agent and a judge model. It costs money. Say so and get a yes before running it. While debugging, use `cd apps/api && uv run python ../../evals/run.py --answers --only id1,id2`.
4. **Read the failures, not only the averages.** They are listed in `evals/report.md`, and each full run is saved in `evals/runs/`. Sort each failure into one of these:
   - the right passage wasn't found: retrieval or chunking
   - it was found but the answer is wrong: prompt or model
   - the answer is right but was refused: the verifier is too strict
   - the expected answer in `golden.jsonl` is wrong: check the source document before you change it
5. **Compare with the last run.** With 60 questions, one question is 1.7 points. Don't call a change of one or two questions an improvement.
6. Commit `evals/results.json`, `evals/report.md` and `README.md` together with the change. The runner fills in the README table. Never edit the numbers by hand, never tune a question to make it pass, and never score `LLM_PROVIDER=offline`.
