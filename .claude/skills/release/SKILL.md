---
name: release
description: Check, deploy and verify a new version of Askbase. Use when asked to release, deploy or ship.
---

# Release

1. **Clean start.** `git status` is empty and `main` is up to date. CI is green on the commit you want to ship.
2. **Evals.** If prompts, retrieval, tools or models changed since the last release, follow `run-evals`. Faithfulness has to be 90% or higher.
3. **Migrations.** For a new migration, check that `alembic upgrade head`, `alembic downgrade -1` and `alembic upgrade head` all work locally. The old API version must be able to run on the new schema for a minute. To remove a column, first ship code that doesn't use it.
4. **Secrets.** `git diff` since the last tag has no keys. New settings are in `.env.example`, and set on the host.
5. **Ask before you deploy.** Production changes need a person's yes.
6. **Deploy.** Push to `main`. Render builds the API and applies migrations at start. Vercel builds the web app. Details are in `docs/deploy.md`.
7. **Check it live**, on a desktop and a phone:
   - `/health` answers
   - the demo opens, and a question about returns shows a highlighted source
   - a question with no answer gets "I don't know" and offers a ticket
   - the usage page shows the new questions with a cost
8. **Tag it.** `git tag vX.Y.Z && git push --tags`, with a short list of what changed for users.
9. **If something is wrong**, roll back to the previous deploy on Render and Vercel first. Look for the cause after that.
