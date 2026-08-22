/**
 * components/PredictionForm.tsx
 * =============================
 * Controlled form that collects property attributes, validates them client-side,
 * calls `POST /predict` through the API client and navigates to the result page.
 *
 * - `location` dropdown is populated from the bundled `locations.json`
 *   (exported by the training notebook, Phase 2). "Other / Not listed" reveals
 *   a free-text input; the backend buckets unknown locations to "other".
 * - Numeric fields are parsed and range-checked before submission.
 * - Loading state disables the form; API errors are shown inline.
 */

import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, predictPrice } from "../api/predictionClient";
import locationsPayload from "../data/locations.json";
import type { LocationsPayload, PredictionRequest } from "../types/prediction";

const locations = locationsPayload as LocationsPayload;

/** Canonical unit sizes the model was trained on (uppercase forms). */
const SIZE_OPTIONS = [
  "1 RK",
  "1 BHK",
  "2 BHK",
  "3 BHK",
  "4 BHK",
  "5 BHK",
  "2 BEDROOM",
  "3 BEDROOM",
  "4 BEDROOM",
  "STUDIO",
];

const FURNISHING_OPTIONS = ["Furnished", "Semi-Furnished", "Unfurnished"];

const PARKING_OPTIONS = [
  { value: "", label: "Unknown" },
  { value: "1", label: "Yes (1 parking)" },
  { value: "0", label: "No (0 parking)" },
];

type FormState = {
  location: string;
  customLocation: string;
  size: string;
  furnishingstatus: string;
  totalSqft: string;
  carpetAreaSqm: string;
  floor: string;
  bathrooms: string;
  balcony: string;
  carParking: string;
};

const INITIAL_STATE: FormState = {
  location: "",
  customLocation: "",
  size: "",
  furnishingstatus: "",
  totalSqft: "",
  carpetAreaSqm: "",
  floor: "",
  bathrooms: "",
  balcony: "",
  carParking: "",
};

type FieldErrors = Partial<Record<keyof FormState, string>>;

export default function PredictionForm() {
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(INITIAL_STATE);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  /** Sorted list of known locations for the dropdown. */
  const locationOptions = useMemo(
    () => [...locations.top_50].sort((a, b) => a.localeCompare(b)),
    [],
  );

  function setField(field: keyof FormState, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
    // Clear the field error as soon as the user edits it.
    setErrors((prev) => (prev[field] ? { ...prev, [field]: undefined } : prev));
    setApiError(null);
  }

  /** Client-side validation. Returns field errors, or {} when valid. */
  function validate(state: FormState): FieldErrors {
    const next: FieldErrors = {};

    const locationValue =
      state.location === locations.other_label ? state.customLocation : state.location;
    if (!locationValue.trim()) {
      next.location = "Please select or enter a location.";
    }

    if (!state.size) next.size = "Please select the unit size.";
    if (!state.furnishingstatus) next.furnishingstatus = "Please select furnishing status.";

    const totalSqft = Number(state.totalSqft);
    if (!state.totalSqft.trim()) {
      next.totalSqft = "Total area is required.";
    } else if (!Number.isFinite(totalSqft) || totalSqft <= 0) {
      next.totalSqft = "Must be a positive number of sqft.";
    } else if (totalSqft > 1_000_000) {
      next.totalSqft = "Looks too large — max 1,000,000 sqft.";
    }

    if (state.carpetAreaSqm.trim()) {
      const carpet = Number(state.carpetAreaSqm);
      if (!Number.isFinite(carpet) || carpet < 0) {
        next.carpetAreaSqm = "Must be a non-negative number (sqm).";
      } else if (carpet > 100_000) {
        next.carpetAreaSqm = "Looks too large — max 100,000 sqm.";
      }
    }

    if (!state.floor.trim()) {
      next.floor = 'Floor is required, e.g. "Ground", "2 out of 5".';
    }

    if (state.bathrooms.trim()) {
      const b = Number(state.bathrooms);
      if (!Number.isInteger(b) || b < 0 || b > 50) next.bathrooms = "Must be an integer 0–50.";
    }
    if (state.balcony.trim()) {
      const b = Number(state.balcony);
      if (!Number.isInteger(b) || b < 0 || b > 50) next.balcony = "Must be an integer 0–50.";
    }

    return next;
  }

  function toRequest(state: FormState): PredictionRequest {
    const locationValue =
      state.location === locations.other_label ? state.customLocation : state.location;

    const num = (value: string): number | null =>
      value.trim() === "" ? null : Number(value);

    return {
      location: locationValue.trim(),
      size: state.size,
      furnishingstatus: state.furnishingstatus,
      total_sqft: Number(state.totalSqft),
      carpet_area_sqm: num(state.carpetAreaSqm),
      floor: state.floor.trim(),
      bathrooms: num(state.bathrooms),
      balcony: num(state.balcony),
      car_parking: state.carParking === "" ? null : Number(state.carParking),
    };
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fieldErrors = validate(form);
    setErrors(fieldErrors);
    if (Object.values(fieldErrors).some(Boolean)) {
      return;
    }

    setIsSubmitting(true);
    setApiError(null);
    try {
      const request = toRequest(form);
      const response = await predictPrice(request);
      navigate("/result", { state: { response, request } });
    } catch (error) {
      setApiError(error instanceof ApiError ? error.message : String(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  const showCustomLocation = form.location === locations.other_label;

  return (
    <form className="prediction-form" onSubmit={handleSubmit} noValidate>
      <div className="form-grid">
        {/* --- Location ------------------------------------------------ */}
        <div className="form-field">
          <label htmlFor="location">Location *</label>
          <select
            id="location"
            value={form.location}
            onChange={(e) => setField("location", e.target.value)}
            className={errors.location ? "invalid" : ""}
          >
            <option value="">Select a location…</option>
            {locationOptions.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
            <option value={locations.other_label}>Other / not listed…</option>
          </select>
          {errors.location && <span className="field-error">{errors.location}</span>}
        </div>

        {/* --- Custom location ------------------------------------------ */}
        {showCustomLocation && (
          <div className="form-field">
            <label htmlFor="customLocation">Custom location *</label>
            <input
              id="customLocation"
              type="text"
              placeholder="e.g. Baner, Pune"
              value={form.customLocation}
              onChange={(e) => setField("customLocation", e.target.value)}
              className={errors.location ? "invalid" : ""}
            />
            {errors.location && <span className="field-error">{errors.location}</span>}
          </div>
        )}

        {/* --- Size ------------------------------------------------------ */}
        <div className="form-field">
          <label htmlFor="size">Unit size *</label>
          <select
            id="size"
            value={form.size}
            onChange={(e) => setField("size", e.target.value)}
            className={errors.size ? "invalid" : ""}
          >
            <option value="">Select size…</option>
            {SIZE_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          {errors.size && <span className="field-error">{errors.size}</span>}
        </div>

        {/* --- Furnishing status ----------------------------------------- */}
        <div className="form-field">
          <label htmlFor="furnishingstatus">Furnishing status *</label>
          <select
            id="furnishingstatus"
            value={form.furnishingstatus}
            onChange={(e) => setField("furnishingstatus", e.target.value)}
            className={errors.furnishingstatus ? "invalid" : ""}
          >
            <option value="">Select status…</option>
            {FURNISHING_OPTIONS.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
          {errors.furnishingstatus && (
            <span className="field-error">{errors.furnishingstatus}</span>
          )}
        </div>

        {/* --- Total sqft ------------------------------------------------- */}
        <div className="form-field">
          <label htmlFor="totalSqft">Total area (sqft) *</label>
          <input
            id="totalSqft"
            type="number"
            min="1"
            step="any"
            placeholder="e.g. 1200"
            value={form.totalSqft}
            onChange={(e) => setField("totalSqft", e.target.value)}
            className={errors.totalSqft ? "invalid" : ""}
          />
          {errors.totalSqft && <span className="field-error">{errors.totalSqft}</span>}
        </div>

        {/* --- Carpet area (sqm, optional) -------------------------------- */}
        <div className="form-field">
          <label htmlFor="carpetAreaSqm">Carpet area (sqm, optional)</label>
          <input
            id="carpetAreaSqm"
            type="number"
            min="0"
            step="any"
            placeholder="e.g. 92.9 — converted to sqft"
            value={form.carpetAreaSqm}
            onChange={(e) => setField("carpetAreaSqm", e.target.value)}
            className={errors.carpetAreaSqm ? "invalid" : ""}
          />
          {errors.carpetAreaSqm && (
            <span className="field-error">{errors.carpetAreaSqm}</span>
          )}
        </div>

        {/* --- Floor ------------------------------------------------------ */}
        <div className="form-field">
          <label htmlFor="floor">Floor *</label>
          <input
            id="floor"
            type="text"
            placeholder='e.g. "Ground", "Basement", "2 out of 5"'
            value={form.floor}
            onChange={(e) => setField("floor", e.target.value)}
            className={errors.floor ? "invalid" : ""}
          />
          {errors.floor && <span className="field-error">{errors.floor}</span>}
        </div>

        {/* --- Bathrooms --------------------------------------------------- */}
        <div className="form-field">
          <label htmlFor="bathrooms">Bathrooms (optional)</label>
          <input
            id="bathrooms"
            type="number"
            min="0"
            max="50"
            step="1"
            placeholder="e.g. 2"
            value={form.bathrooms}
            onChange={(e) => setField("bathrooms", e.target.value)}
            className={errors.bathrooms ? "invalid" : ""}
          />
          {errors.bathrooms && <span className="field-error">{errors.bathrooms}</span>}
        </div>

        {/* --- Balcony ------------------------------------------------------ */}
        <div className="form-field">
          <label htmlFor="balcony">Balconies (optional)</label>
          <input
            id="balcony"
            type="number"
            min="0"
            max="50"
            step="1"
            placeholder="e.g. 1"
            value={form.balcony}
            onChange={(e) => setField("balcony", e.target.value)}
            className={errors.balcony ? "invalid" : ""}
          />
          {errors.balcony && <span className="field-error">{errors.balcony}</span>}
        </div>

        {/* --- Car parking ---------------------------------------------------- */}
        <div className="form-field">
          <label htmlFor="carParking">Car parking (optional)</label>
          <select
            id="carParking"
            value={form.carParking}
            onChange={(e) => setField("carParking", e.target.value)}
          >
            {PARKING_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* API error banner */}
      {apiError && (
        <div className="error-banner" role="alert">
          <strong>Prediction failed:</strong> {apiError}
        </div>
      )}

      <button type="submit" className="submit-button" disabled={isSubmitting}>
        {isSubmitting ? (
          <>
            <span className="spinner" aria-hidden="true" />
            Predicting…
          </>
        ) : (
          "Predict house price"
        )}
      </button>
    </form>
  );
}
