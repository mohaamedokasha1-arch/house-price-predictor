/**
 * pages/HomePage.tsx
 * ==================
 * Landing page: hero with the app pitch, a small live status strip (model name
 * + test R² from GET /health), and the prediction form.
 *
 * The status strip is driven by the resilient API client: it tries
 * VITE_API_BASE_URL first, then the same-origin /api proxy, retrying while a
 * free-tier backend cold-starts. If everything fails, a Retry button lets the
 * user re-probe immediately (e.g. after the API wakes up or env vars change).
 */

import { useEffect, useState } from "react";
import { fetchApiStatus, resetApiConnection } from "../api/predictionClient";
import PredictionForm from "../components/PredictionForm";
import type { HealthResponse } from "../types/prediction";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [viaLabel, setViaLabel] = useState<string | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchApiStatus()
      .then(({ endpoint, health }) => {
        if (cancelled) return;
        setHealth(health);
        setViaLabel(endpoint.label);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setHealthError(error instanceof Error ? error.message : String(error));
      });
    return () => {
      cancelled = true;
    };
  }, [reloadKey]);

  function retryConnection() {
    resetApiConnection();
    setHealth(null);
    setViaLabel(null);
    setHealthError(null);
    setReloadKey((key) => key + 1);
  }

  return (
    <main className="home">
      <section className="hero">
        <span className="eyebrow">Machine Learning · FastAPI · React</span>
        <h1>Predict the price of your <span className="accent">dream home</span></h1>
        <p className="hero-sub">
          Enter the property details below and our Random Forest model — trained on
          8,500+ Indian listings — will estimate its market value in Rupees.
        </p>

        <div className="status-strip" aria-live="polite">
          {health && (
            <>
              <span className="status-dot healthy" aria-hidden="true" />
              <span>
                API online · model: <strong>{health.model}</strong> · test R²{" "}
                <strong>{health.r2_score?.toFixed(4)}</strong>
                {viaLabel && <span className="status-via"> · via {viaLabel}</span>}
              </span>
            </>
          )}
          {!health && !healthError && (
            <>
              <span className="status-dot loading" aria-hidden="true" />
              <span>Contacting the prediction API…</span>
            </>
          )}
          {healthError && (
            <>
              <span className="status-dot offline" aria-hidden="true" />
              <span className="status-warn">API offline — {healthError}</span>
              <button
                type="button"
                className="retry-button"
                onClick={retryConnection}
              >
                Retry
              </button>
            </>
          )}
        </div>
      </section>

      <section className="card">
        <h2>Property details</h2>
        <p className="card-note">
          Fields marked * are required. Optional numeric fields are imputed with
          the training-set median when omitted.
        </p>
        <PredictionForm />
      </section>
    </main>
  );
}
