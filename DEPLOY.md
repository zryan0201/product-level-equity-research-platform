# Deploying the API

The serving layer is a **read-only FastAPI app over a prebuilt SQLite file**
(`product_intel.db`). There is no database server to run. Each release ships an
immutable data snapshot baked into the container image — "rebuild offline,
release with the version." This is the cheapest, lowest-ops way to give the
frontend a real API, and it stays appropriate until you need concurrent writes,
multiple app servers, or live updates (then migrate to Postgres — see the bottom
of this file).

## What's here

| File | Purpose |
| --- | --- |
| `Dockerfile` | Builds the serving image (deps + `app/` + `product_intel.db`) |
| `requirements-serve.txt` | Runtime deps only (FastAPI + uvicorn; no pandas) |
| `.dockerignore` | Keeps ETL/data/tests out of the image |
| `render.yaml` | One-click Render Blueprint |
| `fly.toml` | Fly.io config |

The app reads `DB_PATH` (env var) or defaults to the baked-in
`product_intel.db`. It opens the DB read-only. CORS is currently open
(`allow_origins=["*"]`) — see "Before going public" below.

## Run locally

Without Docker:

```bash
cd app_backend
pip install -r requirements-serve.txt
uvicorn app.main:app --port 8000
# docs: http://127.0.0.1:8000/docs   health: http://127.0.0.1:8000/health
```

With Docker (mirrors production):

```bash
cd app_backend
docker build -t product-intel-api .
docker run -p 8000:8000 product-intel-api
curl localhost:8000/health
```

## Deploy

You need the repo on GitHub first. Pick one platform:

### Render (simplest — uses `render.yaml`)
1. Push the repo to GitHub.
2. Render → **New → Blueprint** → select the repo. It reads `render.yaml`.
3. Deploy. Render injects `$PORT`; the Dockerfile binds to it. Health check
   hits `/health`. Free plan sleeps when idle (first request after idle is slow).

### Fly.io (uses `fly.toml`)
```bash
cd app_backend
fly launch --no-deploy   # accept the existing fly.toml; pick an app name/region
fly deploy
```

### Railway
New Project → Deploy from GitHub repo. Railway auto-detects the `Dockerfile`
and injects `$PORT`. No extra config needed.

## Updating the data (the normal workflow)

Data changes (new SEC filings, more backfill, growth refresh) are **offline**:

```bash
cd app_backend
python3 -m etl.build_database     # rebuilds product_intel.db from the pipeline
python3 -m etl.build_growth       # refreshes the growth layer
python3 -m pytest tests/ -q       # sanity check (expects 31 passing)
git add product_intel.db && git commit -m "data refresh" && git push
```

The push triggers a redeploy (Render/Railway `autoDeploy`; `fly deploy` for Fly),
and the new snapshot goes live. No migrations, no downtime concerns at this size.

### Alternative: swap data without rebuilding the image
If you'd rather upload a new `.db` to a mounted disk instead of rebaking:
1. Attach a persistent disk (Render: uncomment the `disk:` block in `render.yaml`;
   Fly: `fly volumes create data`).
2. Set `DB_PATH=/data/product_intel.db`.
3. Upload the new file to the disk and restart.
Useful later; for a demo, baking into the image is simpler.

## Before going public
- **Tighten CORS**: in `app/main.py`, replace `allow_origins=["*"]` with your
  frontend's domain(s).
- **Custom domain / HTTPS**: all three platforms provide HTTPS automatically;
  add a custom domain in their dashboard.
- The API is read-only and has no secrets, so there's nothing else to lock down
  for a demo.

## When to migrate to Postgres
This SQLite setup is right until you hit one of: writing to the DB **while**
serving (not rebuild+release), running **multiple** app instances against one DB,
or needing users to see new data **without** a redeploy. At that point move to a
serverless Postgres (Neon/Supabase). Migration cost is bounded: most SQL ports
directly, but the **FTS5 full-text search** (in `etl/schema.sql` /
`app/routers/search.py`) must be re-implemented with Postgres `tsvector`/
`pg_trgm`. Keeping the ETL clean (it is) means migrating = "point the writer at
Postgres," not a rewrite.
