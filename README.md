# House Price Predictor

A deployable full-stack house-price prediction app:

- **Frontend:** React + TypeScript + Vite (`frontend/`), deployed on Vercel
- **API:** FastAPI + scikit-learn (`backend/`), deployed on Render
- **Model:** committed deployment artifacts in `models/`

The browser API endpoint is selected at build time with `VITE_API_BASE_URL`. No
browser code falls back to `localhost`; when the variable is absent it uses the
same-origin `/api` path for local proxy/rewrite setups.

## Repository layout

```text
.
├── backend/
│   ├── app/                    # FastAPI application
│   ├── requirements.txt       # production Python dependencies
│   ├── requirements-dev.txt   # test dependencies
│   └── tests/
├── frontend/
│   ├── src/
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── models/
│   ├── house_price.pkl        # model loaded by the API
│   ├── locations.json
│   ├── metrics.json
│   └── feature_columns.json
├── render.yaml                # Render API deployment
└── vercel.json                # Vercel frontend build + SPA routing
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

### 1. Deploy FastAPI on Render

1. Open the Render dashboard and choose **New > Blueprint**.
2. Connect `mohaamedokasha1-arch/house-price-predictor`.
3. Render detects the root `render.yaml`; apply the `house-price-predictor-api`
   service.
4. Wait until this URL returns JSON with `"status": "healthy"`:
   `https://YOUR-RENDER-SERVICE.onrender.com/health`.
5. Copy the service's exact HTTPS base URL, without `/health` and without a
   trailing slash.

The included start command binds Uvicorn to Render's `$PORT`, and the model paths
are resolved from the repository instead of the current working directory.

### 2. Deploy React on Vercel

1. In Vercel choose **Add New > Project** and import the same GitHub repository.
2. Leave **Root Directory** at the repository root (`.`). Do not select
   `frontend/`; the root `vercel.json` already contains the correct monorepo
   install, build, and output paths.
3. Add this environment variable for **Production**, **Preview**, and
   **Development**:

   ```text
   VITE_API_BASE_URL=https://YOUR-RENDER-SERVICE.onrender.com
   ```

4. Click **Deploy**. If the project was already deployed before adding the
   variable, open **Deployments** and redeploy the latest commit.
5. Open the Vercel site. The status strip should say **API online**, prediction
   requests go to the Render HTTPS URL, and **API docs** opens that same deployed
   backend's `/docs` page.

`VITE_API_BASE_URL` is embedded by Vite during the build, so changing it in
Vercel requires a redeploy. Do not set it to `localhost`, and do not include
`/predict`, `/docs`, or a trailing slash.

### Optional: restrict API CORS

The prediction API is public, has no cookies/authentication, and defaults to
`CORS_ORIGINS=["*"]` so Vercel production and preview domains work immediately.
To restrict it later, set this Render environment variable and redeploy:

```text
CORS_ORIGINS=["https://your-project.vercel.app"]
```

The value must be a JSON array, not a comma-separated string.

## Push updates to GitHub

For normal work on `main`:

```bash
git status
git add .
git commit -m "Configure production frontend and FastAPI deployment"
git push origin main
```

After the one-time Render and Vercel setup above, both platforms auto-deploy new
commits from the connected production branch. Verify each release with:

```text
https://YOUR-RENDER-SERVICE.onrender.com/health
https://YOUR-VERCEL-SITE.vercel.app
```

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
