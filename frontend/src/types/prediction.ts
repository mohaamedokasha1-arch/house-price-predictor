/**
 * types/prediction.ts
 * ===================
 * TypeScript contracts mirroring the FastAPI backend (Phase 3):
 * Pydantic `PredictionRequest` / `PredictionResponse` / `HealthResponse`.
 */

/** Payload sent to `POST /predict` — mirrors backend PredictionRequest. */
export interface PredictionRequest {
  /** Property location, e.g. "Whitefield". Unknown values are bucketed to "other". */
  location: string;
  /** Unit size, e.g. "2 BHK", "3 BEDROOM", "1 RK", "STUDIO". */
  size: string;
  /** "Furnished" | "Semi-Furnished" | "Unfurnished". */
  furnishingstatus: string;
  /** Total built-up area in square feet (> 0). */
  total_sqft: number;
  /** Carpet area in SQUARE METRES (optional — imputed with the median if omitted). */
  carpet_area_sqm?: number | null;
  /** Floor as a string: "Ground", "Basement", "2 out of 5", "4". */
  floor: string;
  /** Number of bathrooms (optional). */
  bathrooms?: number | null;
  /** Number of balconies (optional). */
  balcony?: number | null;
  /** 1 = parking available, 0 = not (optional). */
  car_parking?: number | null;
}

/** Response of `POST /predict` — mirrors backend PredictionResponse. */
export interface PredictionResponse {
  /** Unique id of this prediction request. */
  request_id: string;
  /** Predicted price in Indian Rupees (₹). */
  predicted_price: number;
  /** Indian-formatted price, e.g. "₹ 69,38,498". */
  formatted_price: string;
  /** ISO 4217 currency code — always "INR". */
  currency: string;
  /** Name of the model that produced the prediction ("Random Forest"). */
  model: string;
  /** Test-set R² of the deployed model. */
  r2_score: number | null;
  /** UTC timestamp of model training. */
  trained_at: string | null;
  /** ISO timestamp of the response creation. */
  timestamp: string;
}

/** Response of `GET /health` — mirrors backend HealthResponse. */
export interface HealthResponse {
  status: "healthy" | "degraded";
  model_loaded: boolean;
  model: string | null;
  r2_score: number | null;
  trained_at: string | null;
  version: string | null;
  uptime_seconds: number | null;
}

/** FastAPI validation-error entry (422). */
export interface ValidationErrorItem {
  loc: (string | number)[];
  msg: string;
  type: string;
}

/** Normalised error shape used across the frontend. */
export interface ApiErrorBody {
  detail: string | ValidationErrorItem[];
}

/** Shape of the bundled models/locations.json. */
export interface LocationsPayload {
  generated_at: string;
  other_label: string;
  top_50: string[];
}
