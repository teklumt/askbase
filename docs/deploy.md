# Deploy

The web app goes to Vercel, the API to Render, and the database to a Postgres host with pgvector. All of them have a free plan that is enough for a demo.

The API image can run on its own on a small server. With `PREPARE_DATABASE=1` it applies migrations and loads the demo tenant at start. With `EMBEDDED_WORKER=true` it also does the worker's job. That was tested with a 512 MB memory limit.

## 1. Database

Create a Postgres 16 or newer database with the `vector` extension available, for example on [Neon](https://neon.tech). Copy the direct connection string, not the pooled one. The first migration creates the `askbase_app` role, so the user in that string needs the right to create roles.

Render's own free Postgres [expires after 30 days](https://render.com/docs/free).

## 2. API

1. In Render, choose **New > Blueprint** and pick this repository. It reads `render.yaml`.
2. Fill in `DATABASE_ADMIN_URL` (from step 1) and `ANTHROPIC_API_KEY`. Render generates the other secrets.
3. Wait for the first deploy, then open `https://<your-api>.onrender.com/health`.

The owner password is in the service's environment as `DEMO_OWNER_PASSWORD`. Keep it private. The member login is public on purpose.

A free Render service sleeps after 15 minutes without visitors, and the next visitor waits about a minute. A paid instance avoids that.

## 3. Web app

1. In Vercel, import the repository and set **Root Directory** to `apps/web`.
2. Set these variables:

| Name | Value |
| --- | --- |
| `API_URL` | the Render address, without a slash at the end |
| `NEXTAUTH_URL` | the Vercel address |
| `NEXTAUTH_SECRET` | the output of `openssl rand -hex 32` |
| `ALLOW_SIGNUP` | `false` |

If the web app reaches the API at a private address, also set `PUBLIC_API_URL` to the public one. The Admin page shows it in the MCP settings.

## 4. Before you share the link

- [ ] Set a monthly spend limit in the [Claude Console](https://platform.claude.com). `GLOBAL_MONTHLY_USD_CAP` is the limit in the code, and this is the one behind it.
- [ ] In GitHub, under **Settings > Advanced Security**, turn on secret scanning and push protection.
- [ ] Sign in with the demo and check that there is no Admin page.
- [ ] Ask one question from a phone.

## Larger setup

`infra/docker-compose.yml` shows the full form: the API, the worker and migrations as separate containers from the same image. Leave `PREPARE_DATABASE` and `EMBEDDED_WORKER` unset there.
