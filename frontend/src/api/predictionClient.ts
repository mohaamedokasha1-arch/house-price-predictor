/**
 * Typed HTTP client for the FastAPI prediction service.
 *
 * Production deployments must set VITE_API_BASE_URL in the frontend host
 * (for example, https://house-price-predictor-api.onrender.com). When it is
 * omitted the client uses the same-origin /api path, which is useful for local
 * development through Vite's server-side proxy and for hosts with an API
 * rewrite. The browser never falls back to localhost.
 */

import axios, { AxiosError, type AxiosInstance } from "axios";
import type {
  ApiErrorBody,
  HealthResponse,
  PredictionRequest,
  PredictionResponse,
} from "../types/prediction";

function resolveApiBaseUrl(): string {
  const configuredUrl = (import.meta.env.VITE_API_BASE_URL ?? "").trim();
  const baseUrl = configuredUrl || "/api";

  // Avoid axios producing a double slash when callers append /predict, etc.
  return baseUrl === "/" ? "" : baseUrl.replace(/\/+$/, "");
}

/** Base URL selected at Vite build time. */
export const API_BASE_URL = resolveApiBaseUrl();

/** Build a browser link (for example, the Swagger docs URL) from the API base. */
export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

/** POST /predict — get the estimated price for a property. */
export async function predictPrice(request: PredictionRequest): Promise<PredictionResponse> {
  try {
    const { data } = await apiClient.post<PredictionResponse>("/predict", request);
    return data;
  } catch (error) {
    throw new ApiError(getErrorMessage(error), error);
  }
}

/** GET /health — check that the API and model are ready. */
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
  if (!error.response) {
    return (
      `Cannot reach the prediction API at ${API_BASE_URL || "this origin"}. ` +
      "Check VITE_API_BASE_URL and confirm that the backend deployment is healthy."
    );
  }

  const { status, data } = error.response;
  if (status === 404 && API_BASE_URL === "/api") {
    return (
      "The same-origin /api endpoint is not configured. Set VITE_API_BASE_URL " +
      "to the public HTTPS URL of the deployed FastAPI service and redeploy."
    );
  }

  if (status === 422 && data?.detail) {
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
