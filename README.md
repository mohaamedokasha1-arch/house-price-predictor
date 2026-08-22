# House Price Predictor

A deployable full-stack house-price prediction app:

- **Frontend:** React + TypeScript + Vite (`frontend/`), deployed on Vercel
- **API:** FastAPI + scikit-learn (`backend/`), deployed on Railway or Render
- **Model:** committed deployment artifacts in `models/`

The browser API endpoint is resolved with a resilient fallback chain:

1. `VITE_API_BASE_URL` (baked in at build time) — the absolute HTTPS URL of
   the deployed FastAPI service. Pasting mistakes (a trailing `/predict`,
   `/docs`, `/health` or trailing slash) are auto-corrected.
2. Same-origin `/api` — a POST-preserving Vercel serverless proxy that reads
   the `API_BASE_URL` env var **at request time** (no rebuild needed).

The client probes each candidate via `GET /health`, pins the first one that
answers, retries for ~40s while a free-tier backend cold-starts, fails over
automatically if an endpoint dies mid-session, and offers a **Retry** button
when everything is unreachable. The site therefore shows green as soon as
*either* environment variable points at a healthy backend.

## Repository layout

```text
.
├── backend/
│   ├── app/                    # FastAPI application
│   ├── requirements.txt       # production Python dependencies
│   ├── requirements-dev.txt   # test dependencies
│   └── tests/
├── frontend/
│   ├── api/[...path].js       # POST-preserving /api proxy (frontend-rooted Vercel projects)
│   ├── src/
│   ├── .env.example
│   ├── package.json
│   ├── vercel.json            # rewrites when the Vercel root is frontend/
│   └── vite.config.ts
├── models/
│   ├── house_price.pkl        # model loaded by the API
│   ├── locations.json
│   ├── metrics.json
│   └── feature_columns.json
├── requirements.txt           # root Python auto-detection entrypoint
├── railway.json               # Railway API deployment
├── render.yaml                # Render API deployment alternative
├── api/[...path].js           # POST-preserving /api proxy (repo-rooted Vercel projects)
├── scripts/verify_deployment.sh  # post-deploy smoke test (API + site + proxy)
└── vercel.json                # Vercel build config when the project root is the repo root
```

## Run locally

### 1. API

```bash
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API health: `http://localhost:8000/health`

### 2. Frontend

In another terminal, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

No frontend environment file is required locally. The browser calls `/api`, and
Vite proxies that path to the local API. To use another local API address, create
`frontend/.env.local` with `API_PROXY_TARGET=http://...`.

## Deploy the complete app

Deploy the backend first because its public URL is needed by the frontend build.

### 1. Deploy FastAPI (use one option)

#### Option A — existing Railway project (fastest)

The repository includes `railway.json` and a root `requirements.txt`, so the
already-connected Railway service can deploy without dashboard build commands.

1. Merge/push the code to the branch watched by Railway.
2. In the Railway service, keep **Root Directory** at the repository root.
3. Redeploy the latest commit. Railway uses Railpack, starts Uvicorn on `$PORT`,
   and checks `/health` before marking the release healthy.
4. Generate/copy the service's public domain and verify
   `https://YOUR-RAILWAY-DOMAIN/health` returns `"status": "healthy"`.

#### Option B — Render Blueprint

1. Open the Render dashboard and choose **New > Blueprint**.
2. Connect `mohaamedokasha1-arch/house-price-predictor`.
3. Apply the `house-price-predictor-api` service detected from `render.yaml`.
4. Verify `https://YOUR-RENDER-SERVICE.onrender.com/health` returns
   `"status": "healthy"`.

For either option, copy the API's exact HTTPS base URL without `/health` and
without a trailing slash. Model paths are resolved from the repository instead
of the current working directory.

### 2. Deploy React on Vercel

1. In Vercel choose **Add New > Project** and import the same GitHub repository.
2. **Root Directory** — both options work; pick one and keep it:
   - **Repo root (`.`)** — recommended. The root `vercel.json` contains the
     monorepo install/build/output commands, and the root `api/` folder deploys
     the POST-preserving proxy.
   - **`frontend/`** — also fine. Vercel auto-detects Vite, and
     `frontend/vercel.json` + `frontend/api/[...path].js` provide the same
     rewrites and proxy.
3. Add these environment variables for **Production**, **Preview**, and
   **Development** (either one alone unblocks the app; set both):

   ```text
   VITE_API_BASE_URL=https://YOUR-PUBLIC-API-DOMAIN
   API_BASE_URL=https://YOUR-PUBLIC-API-DOMAIN
   ```

   `VITE_API_BASE_URL` is baked into the browser bundle by Vite **at build
   time** — changing it requires a redeploy. `API_BASE_URL` is read by the
   Vercel `/api/*` proxy **at request time** so `POST /predict` is forwarded to
   FastAPI **as POST**. Do not point either variable at the Vercel frontend
   URL, and include only the origin — no `/predict`, `/docs`, or trailing
   slash (pasting mistakes are auto-corrected, but start clean).

4. Click **Deploy**. If the project already existed before adding the
   variables, open **Deployments → ⋯ → Redeploy** so the new values are baked
   into a fresh build.
5. Verify the whole chain with one command:

   ```bash
   bash scripts/verify_deployment.sh https://YOUR-PUBLIC-API-DOMAIN https://YOUR-SITE.vercel.app
   ```

6. Open the Vercel site. The status strip should say **API online** (hover/see
   the `via …` suffix to learn which endpoint answered), prediction requests
   succeed, and **API docs** opens the deployed backend's `/docs` page.

#### How the "API offline" bugs were fixed

- **405 Method Not Allowed** — the prediction route is **POST-only**
  (`POST /predict`). The old Vercel catch-all rewrite sent every method,
  including form `POST`s, to static `index.html`, so Vercel answered 405.
  `/api/*` is now a serverless proxy that preserves the request method; the
  SPA fallback no longer intercepts `/api`, `/predict`, or `/health`, and
  `GET /predict` intentionally returns a proper 405.
- **"API offline" despite a correct URL** — the health check is no longer a
  single build-time-locked request. The client now (a) auto-corrects pasted
  URL mistakes, (b) falls back from `VITE_API_BASE_URL` to the same-origin
  `/api` proxy, (c) retries for ~40s while Render/Railway free tiers cold-start
  (free dynos sleep after ~15 min idle — the *first* request after a sleep is
  slow), (d) fails over mid-session if an endpoint dies, and (e) shows a
  **Retry** button instead of a dead end.
- **localhost** values are ignored on deployed sites (a browser on
  `your-site.vercel.app` can never reach your laptop) and never cause a false
  offline state.

#### Troubleshooting: still seeing "API offline"?

| Symptom | Fix |
| --- | --- |
| Offline with `via` never appearing | No endpoint answered. Check both env vars exist in Vercel for the **Production** environment, then **Redeploy** (a build without `VITE_API_BASE_URL` bakes in the fallback — which still works via `API_BASE_URL`). |
| Backend URL itself fails | Open `https://YOUR-API/health` in a browser. Free-tier services sleep; the client retries ~40s, then press **Retry** once the service is warm. |
| `/api/health` 503 through the site | The proxy works but `API_BASE_URL` (and `VITE_API_BASE_URL`) is unset on Vercel. Set it and redeploy. |
| 405 on form submit | The request never reached the API — a rewrite served a static file. Confirm the deployment uses the `vercel.json` shipped here (root or `frontend/`) and that `/api/*` is excluded from the SPA catch-all. |
| Changed env var, no effect | `VITE_API_BASE_URL` is build-time: **Deployments → ⋯ → Redeploy** after saving it. |

### Optional: restrict API CORS

The prediction API is public, has no cookies/authentication, and defaults to
`CORS_ORIGINS=["*"]` so Vercel production and preview domains work immediately.
To restrict it later, set this environment variable on the API host and redeploy:

```text
CORS_ORIGINS=["https://your-project.vercel.app"]
```

The value must be a JSON array, not a comma-separated string.

## Push updates to GitHub

For normal work on `main`:

```bash
git status
git add .
git commit -m "Fix frontend API connection and POST /predict deployment"
git push origin main
```

Or use the safe one-command helper (refuses to commit secrets/`.env` files,
supports token, GitHub CLI and SSH auth, and can create the repo if missing):

```bash
bash scripts/push_to_github.sh                      # pushes to the existing origin
bash scripts/push_to_github.sh -r <owner>/<repo>    # HTTPS with GITHUB_TOKEN or gh
```

After the one-time API-host and Vercel setup above, both platforms auto-deploy
new commits from the connected production branch. Verify each release with:

```bash
bash scripts/verify_deployment.sh https://YOUR-PUBLIC-API-DOMAIN https://YOUR-VERCEL-SITE.vercel.app
```

A green result plus the status strip saying **API online** on the site means
the deployment is fully working.

## Verify before pushing

```bash
cd frontend && npm ci && npm run build && cd ..
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend && pytest -v
```

## Retrain the model

The deployed `.pkl` artifact is already included. To regenerate it from
`data/house_prices.csv`:

```bash
source .venv/bin/activate
python scripts/train_model.py
```

Retraining also refreshes the backend/frontend location metadata and model
metrics. Commit all changed files in `models/` together so their versions stay in
sync.
