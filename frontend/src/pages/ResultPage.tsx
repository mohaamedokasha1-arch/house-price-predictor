/**
 * pages/ResultPage.tsx
 * ====================
 * Shows the prediction result, the property summary that produced it and
 * model metadata. The payload arrives via router state; a hard refresh on
 * `/result` (no state) redirects back to the form.
 */

import { useLocation, useNavigate, Navigate } from "react-router-dom";
import type { PredictionRequest, PredictionResponse } from "../types/prediction";

type ResultState = {
  response: PredictionResponse;
  request: PredictionRequest;
};

function formatInr(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export default function ResultPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as ResultState | null;

  // No state (e.g. user refreshed /result) → send them back to the form.
  if (!state?.response) {
    return <Navigate to="/" replace />;
  }

  const { response, request } = state;

  const rows: { label: string; value: string }[] = [
    { label: "Location", value: request.location },
    { label: "Unit size", value: request.size },
    { label: "Furnishing", value: request.furnishingstatus },
    { label: "Total area", value: `${request.total_sqft.toLocaleString("en-IN")} sqft` },
    {
      label: "Carpet area",
      value:
        request.carpet_area_sqm != null
          ? `${request.carpet_area_sqm} sqm (≈ ${(request.carpet_area_sqm * 10.764).toFixed(0)} sqft)`
          : "Not provided (imputed)",
    },
    { label: "Floor", value: request.floor },
    { label: "Bathrooms", value: request.bathrooms != null ? String(request.bathrooms) : "Not provided" },
    { label: "Balconies", value: request.balcony != null ? String(request.balcony) : "Not provided" },
    {
      label: "Car parking",
      value: request.car_parking == null ? "Not provided" : request.car_parking === 1 ? "Yes" : "No",
    },
  ];

  return (
    <main className="result">
      <section className="card result-card">
        <span className="eyebrow">Prediction complete</span>
        <h1 className="result-price">{response.formatted_price}</h1>
        <p className="result-caption">
          Estimated market value · {response.currency} · model{" "}
          <strong>{response.model}</strong>
        </p>

        <div className="result-metrics">
          <div className="metric">
            <span className="metric-value">{formatInr(response.predicted_price)}</span>
            <span className="metric-label">exact prediction</span>
          </div>
          <div className="metric">
            <span className="metric-value">
              {response.r2_score != null ? response.r2_score.toFixed(4) : "—"}
            </span>
            <span className="metric-label">test R² score</span>
          </div>
          <div className="metric">
            <span className="metric-value">
              {response.trained_at ? formatDate(response.trained_at) : "—"}
            </span>
            <span className="metric-label">model trained</span>
          </div>
        </div>

        <h2 className="summary-title">Property summary</h2>
        <dl className="summary-grid">
          {rows.map((row) => (
            <div className="summary-row" key={row.label}>
              <dt>{row.label}</dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>

        <p className="result-meta">
          Request ID: <code>{response.request_id}</code> ·{" "}
          {formatDate(response.timestamp)}
        </p>

        <div className="result-actions">
          <button type="button" className="submit-button" onClick={() => navigate("/")}>
            ← New prediction
          </button>
        </div>

        <p className="disclaimer">
          The prediction is an estimate produced by a machine-learning model on
          historical listings. Actual market prices depend on many more factors
          (negotiation, condition, market timing) and should be validated with a
          professional valuator.
        </p>
      </section>
    </main>
  );
}
