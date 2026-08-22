/**
 * api/predictionClient.ts
 * =======================
 * Thin axios wrapper around the FastAPI backend (Phase 3).
 *
 * The base URL is injected at build time from `VITE_API_BASE_URL`
 * (see `.env.example`); it falls back to http://localhost:8000 so the app
 * works out of the box with `uvicorn app.main:app --port 8000`.
 */

import axios, { AxiosError, type AxiosInstance } from "axios";
import type {
  ApiErrorBody,
  HealthResponse,
  PredictionRequest,
  PredictionResponse,
} from "../types/prediction";

/**
 * Resolve the API base URL:
 *  1. `VITE_API_BASE_URL` set to an absolute URL (e.g. http://localhost:8000)
 *     → used directly (spec default — requires the backend CORS allowlist).
 *  2. `VITE_API_BASE_URL` set to a same-origin path (e.g. "/api")
 *     → the Vite dev-server proxy forwards /api/* to the backend (no CORS,
 *     works inside sandboxed/preview environments).
 *  3. Unset → falls back to http://localhost:8000.
 */
function resolveApiBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL ?? "").trim();
  if (raw === "") {
    return "http://localhost:8000";
  }
  return raw;
}

/** Base URL of the backend API. */
export const API_BASE_URL: string = resolveApiBaseUrl();

/** Shared axios instance with sane defaults. */
export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

/**
 * POST /predict — get the predicted house price for a property.
 * @throws ApiError with a human-readable message on failure.
 */
export async function predictPrice(request: PredictionRequest): Promise<PredictionResponse> {
  try {
    const { data } = await apiClient.post<PredictionResponse>("/predict", request);
    return data;
  } catch (error) {
    throw new ApiError(getErrorMessage(error), error);
  }
}

/**
 * GET /health — readiness probe (used to display model info on the home page).
 */
export async function fetchHealth(): Promise<HealthResponse> {
  try {
    const { data } = await apiClient.get<HealthResponse>("/health");
    return data;
  } catch (error) {
    throw new ApiError(getErrorMessage(error), error);
  }
}

/** Human-readable error carrying the original axios error. */
export class ApiError extends Error {
  readonly cause: unknown;
  readonly status: number | null;

  constructor(message: string, cause: unknown) {
    super(message);
    this.name = "ApiError";
    this.cause = cause;
    this.status =
      axios.isAxiosError(cause) && cause.response ? cause.response.status : null;
  }
}

/** Extract the most useful message from any thrown error. */
export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (axios.isAxiosError(error)) {
    return describeAxiosError(error);
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Unexpected error — please try again.";
}

function describeAxiosError(error: AxiosError<ApiErrorBody>): string {
  // No response received (backend down / CORS / network).
  if (!error.response) {
    return (
      "Cannot reach the API at " +
      API_BASE_URL +
      ". Make sure the backend is running (uvicorn app.main:app --port 8000)."
    );
  }
  const { status, data } = error.response;

  if (status === 422 && data?.detail) {
    // FastAPI validation errors: collect the field messages.
    if (typeof data.detail === "string") {
      return data.detail;
    }
    return data.detail
      .map((item) => {
        const field = item.loc.filter((part) => typeof part === "string").join(".");
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .join("; ");
  }

  if (typeof data?.detail === "string") {
    return data.detail;
  }
  return `Request failed with status ${status}.`;
}
