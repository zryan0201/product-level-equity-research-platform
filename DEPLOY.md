# Deploy ProductIntel

For a new laptop, follow [Run It](README.md#run-it). This guide distinguishes the local web app, the read-only API image and the hosted research functions. Run commands from the cloned repository root, not an `app_backend` subfolder.

## API only

The committed SQLite database and evidence snapshots are ready to serve. They must stay together. Do not rebuild the database, initialize Git again, or copy personal configuration to a new computer.

With a Python virtual environment active:

~~~sh
python -m pip install -r requirements-serve.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Alternatively, with a running Docker engine:

~~~sh
docker build -t product-intel-api .
docker run --rm -p 127.0.0.1:8000:8000 product-intel-api
~~~

This starts **only the API**. Visit [health](http://127.0.0.1:8000/health), [company search](http://127.0.0.1:8000/search?q=CIEN) and [API docs](http://127.0.0.1:8000/docs). To test the API and JSON evidence stores from another terminal:

~~~sh
python -c "from run_local import check_api; check_api('http://127.0.0.1:8000')"
~~~

For a separately started UI, run `npm ci` and `npm run dev` inside `frontend`. The local default is port 8000. The API accepts the local Vite origins on ports 5100–5199 and the configured production and preview origins; see [app/main.py](app/main.py). A custom domain needs its own explicit origin. A custom `DB_PATH` overrides the default read-only DB, not the accompanying JSON snapshots.

## Optional live features

For the expanded SEC search directory, set the public feed URL before launching the app. For live EDGAR reads set a real project identifier and monitored contact in the **server-only** `SEC_USER_AGENT` environment variable. Never put this contact in a `VITE_` variable, Git, or screenshots. It is optional for the frozen demo. These commands assume the first local installation is complete.

macOS/Linux, using a shell where the optional contact is already configured:

~~~sh
export VITE_SEC_FEED_URL=https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json
python3.11 run_local.py
~~~

Windows PowerShell:

~~~powershell
$env:VITE_SEC_FEED_URL = "https://raw.githubusercontent.com/zryan0201/product-level-equity-research-platform/sec-feed/market.json"
py -3.11 run_local.py
~~~

The Vite development server runs the local research handlers. Without live SEC access, a recent scheduled index may still cover some companies. Filings, official web pages and search services have independent coverage and rate limits. Do not interpret missing evidence as a zero score.

## Hosted deployment

- **API:** use the repository-root [Dockerfile](Dockerfile) and [Render blueprint](render.yaml) or an equivalent container host. Bind to the injected `PORT` and check `/health`. The image includes the serving database and four evidence stores, not the frontend.
- **Web:** use `frontend` as the base directory, `npm run build` as the build command and `dist` as the publish directory. Configure the public `VITE_API_BASE` at build time for your own API. The production default points to the original project. See [netlify.toml](frontend/netlify.toml) and [functions](frontend/netlify/functions). Serving only the static bundle does not deploy the functions.
- **Live tools:** provision `SEC_USER_AGENT` in the functions environment and set the public build flag `VITE_LIVE_DISCOVERY=true` to enable live reads. The scheduled data job uses a separate GitHub secret. Forks do not inherit secrets. Review [refresh and publication settings](README.md#what-updates-automatically) before enabling publishing in a fork.
- **Release gate:** the [workflow](.github/workflows/verify.yml) checks application tests, fresh setup, browser replay and a second start on three operating systems, plus the Linux API container. Publishing requires the checks and the production build hook. A passing local test is not evidence that a hosted deployment has completed.

## Troubleshooting

- Keep the database and JSON files from one revision. If the old Windows checkout converted line endings, use a fresh clone in another folder. Do not disable checksums or delete your existing work.
- Do not copy `.venv` or `node_modules` between machines. After a dependency change, rerun the installer.
- If a manual server reports a port conflict, use the launcher instead. Open the printed UI URL, not the API URL.
- Data rebuilds are a separate [offline workflow](docs/research-methodology.md#rebuilding-and-testing). They are not part of installation.
