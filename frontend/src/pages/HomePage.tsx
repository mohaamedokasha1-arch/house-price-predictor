/**
 * pages/HomePage.tsx
 * ==================
 * Landing page: hero with the app pitch, a small live status strip (model name
 * + test R² from GET /health), and the prediction form.
 */

import { useEffect, useState } from "react";
import { fetchHealth } from "../api/predictionClient";
import PredictionForm from "../components/PredictionForm";
import type { HealthResponse } from "../types/prediction";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchHealth()
      .then((data) => {
        if (!cancelled) setHealth(data);
      })
      .catch((error: unknown) => {
        if (!cancelled) setHealthError(error instanceof Error ? error.message : String(error));
      });
    return () => {
      cancelled = true;
    };
  }, []);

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
