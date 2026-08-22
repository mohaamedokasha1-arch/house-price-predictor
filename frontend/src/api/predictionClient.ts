/**
 * Typed HTTP client for the FastAPI prediction service.
 *
 * HOW THE API URL IS RESOLVED (in priority order)
 * ===============================================
 *  1. `VITE_API_BASE_URL` — the absolute HTTPS URL of the deployed FastAPI
 *     service (e.g. https://house-price-predictor-api.onrender.com), baked in
 *     by Vite at build time. Common pasting mistakes are auto-corrected:
 *     trailing slashes and stray `/predict`, `/health`, `/docs` or `/api`
 *     suffixes are stripped.
 *  2. Same-origin `/api` — the Vercel serverless proxy in `api/[...path].js`
 *     (deployed from BOTH the repo root and `frontend/`), which forwards to
 *     the backend origin configured in the `API_BASE_URL` (or
 *     `VITE_API_BASE_URL`) env var *at request time*.
 *
 * The client probes each candidate's GET /health, remembers the first one that
 * answers, and uses it for POST /predict. If that endpoint later dies
 * (redeploy / cold restart), the next prediction automatically re-probes and
 * fails over. Health probes retry with back-off so a free-tier backend waking
 * from zero traffic does not render "API offline".
 *
 * `/predict` is POST-only. Never GET — FastAPI and the Vercel /api proxy both
 * return 405 Method Not Allowed for GET /predict.
 */

import axios, { AxiosInstance } from "axios";
import type {
  ApiErrorBody,
  HealthResponse,
  PredictionRequest,
  PredictionResponse,
} from "../types/prediction";

/** One candidate location of the prediction API. */
export interface ApiEndpoint {
  /** Axios baseURL — an absolute https URL or the same-origin "/api" path. */
  baseUrl: string;
  /** Human-readable origin of the candidate (shown in diagnostics). */
  label: string;
}

/** Result of a successful connection probe. */
export interface ApiStatus {
  endpoint: ApiEndpoint;
  health: HealthResponse;
}

/** Health requests are short so cold-start retries happen quickly. */
const HEALTH_TIMEOUT_MS = 10_000;
/** Waits between health attempts — tolerates ~40s of backend cold start. */
const COLD_START_RETRY_DELAYS_MS = [1_500, 3_000, 6_000];

const PROXY_BASE_URL = "/api";
const LOCAL_HOST_PATTERN = /^(localhost|127\.0\.0\.1|\[::1\])$/i;
const LOCAL_URL_PATTERN = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?(\/|$)/i;

/* ------------------------------------------------------------------ config */

/** Trim a user-supplied URL and strip common copy/paste mistakes. */
function normalizeBaseUrl(raw: string): string {
  let url = raw.trim();
  if (!url) return "";
  // Only absolute http(s) URLs get suffix surgery; "/api" is used as-is.
  if (!/^https?:\/\//i.test(url)) return url.replace(/\/+$/, "");
  // Strip repeated trailing slashes first, then well-known endpoint paths a
  // user may have copied from the docs (possibly chained: "…/predict/").
  url = url.replace(/\/+$/, "");
  for (const suffix of ["/predict", "/health", "/docs", "/openapi.json", "/api"]) {
    const pattern = new RegExp(`${suffix}/?$`, "i");
    let previous: string;
    do {
      previous = url;
      url = url.replace(pattern, "");
    } while (url !== previous);
  }
  return url;
}

function isLocalHostname(hostname: string): boolean {
  return LOCAL_HOST_PATTERN.test(hostname);
}

/** Candidate endpoints, most preferred first, de-duplicated. */
function buildEndpoints(): ApiEndpoint[] {
  const endpoints: ApiEndpoint[] = [];
  const configured = normalizeBaseUrl(import.meta.env.VITE_API_BASE_URL ?? "");
  const runningLocally =
    typeof window !== "undefined" && isLocalHostname(window.location.hostname);

  if (configured && configured !== PROXY_BASE_URL) {
    if (LOCAL_URL_PATTERN.test(configured) && !runningLocally) {
      // A deployed site can never reach the developer's machine. Skip the
      // broken value and let the same-origin proxy take over.
      console.warn(
        `[api] Ignoring VITE_API_BASE_URL="${configured}" — localhost is ` +
          "unreachable from a deployed site. Using the same-origin /api proxy. " +
          "Set VITE_API_BASE_URL to the public HTTPS URL of the API on Vercel.",
      );
    } else {
      endpoints.push({ baseUrl: configured, label: "VITE_API_BASE_URL" });
    }
  }
  endpoints.push({ baseUrl: PROXY_BASE_URL, label: "same-origin /api proxy" });

  return endpoints.filter(
    (endpoint, index, all) =>
      all.findIndex((other) => other.baseUrl === endpoint.baseUrl) === index,
  );
}

/** Candidate API locations for this build. */
export const API_ENDPOINTS: ApiEndpoint[] = buildEndpoints();

/** Base URL of the endpoint the client is currently using (null = unknown). */
export function activeApiBaseUrl(): string | null {
  return activeEndpoint ? activeEndpoint.baseUrl : (API_ENDPOINTS[0]?.baseUrl ?? null);
}

/** Build a browser link (e.g. the Swagger docs URL) from the active API base. */
export function apiUrl(path: string): string {
  const base = activeApiBaseUrl() ?? "";
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${base}${normalizedPath}`;
}

/* ------------------------------------------------------------------ client */

const clients = new Map<string, AxiosInstance>();

/** Axios instance per candidate base URL. */
function clientFor(baseUrl: string): AxiosInstance {
  let client = clients.get(baseUrl);
  if (!client) {
    client = axios.create({
      baseURL: baseUrl,
      timeout: 30_000,
      // 301/302 after POST can be replayed as GET by HTTP clients — that 405s
      // FastAPI's POST-only /predict. Do not follow redirects.
      maxRedirects: 0,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
    });
    clients.set(baseUrl, client);
  }
  return client;
}

/* --------------------------------------------------- connection resolution */

let activeEndpoint: ApiEndpoint | null = null;
let readyPromise: Promise<ApiStatus> | null = null;
let lastHealth: HealthResponse | null = null;

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** True when the request never got an HTTP answer (network/timeout/CORS). */
function isNetworkError(error: unknown): boolean {
  return axios.isAxiosError(error) && !error.response;
}

/**
 * GET {base}/health once. Resolves with the health body on any 2xx answer.
 * Resolves with null when the endpoint answered "no" (HTTP error) or never
 * answered after every cold-start retry.
 */
async function probeEndpoint(endpoint: ApiEndpoint): Promise<HealthResponse | null> {
  for (let attempt = 0; attempt <= COLD_START_RETRY_DELAYS_MS.length; attempt += 1) {
    if (attempt > 0) await delay(COLD_START_RETRY_DELAYS_MS[attempt - 1]);
    try {
      const { data } = await clientFor(endpoint.baseUrl).request<HealthResponse>({
        url: "/health",
        method: "GET",
        timeout: HEALTH_TIMEOUT_MS,
      });
      return data;
    } catch (error) {
      if (isNetworkError(error)) continue; // cold start / DNS hiccup → retry
      return null; // real HTTP answer (404/503/…) → endpoint unusable
    }
  }
  return null;
}

function offlineMessage(): string {
  const tried = API_ENDPOINTS.map(
    (endpoint) => `${endpoint.baseUrl} (${endpoint.label})`,
  ).join(" → then ");
  return (
    `Cannot reach the prediction API. Tried: ${tried}. ` +
    "Fix: set VITE_API_BASE_URL (browser) and API_BASE_URL (/api proxy) on Vercel " +
    "to the public HTTPS URL of the FastAPI service, then REDEPLOY — Vite bakes " +
    "VITE_API_BASE_URL in at build time. Verify https://YOUR-API-DOMAIN/health " +
    "returns status healthy. Free-tier APIs take ~30–60s to wake from zero " +
    "traffic; the client retries automatically, and you can press Retry once warm."
  );
}

/**
 * Probe every candidate endpoint and pin the first healthy one. Concurrent
 * callers share a single probe. Throws ApiError when everything fails.
 */
export function ensureApiReady(): Promise<ApiStatus> {
  if (activeEndpoint && lastHealth) {
    return Promise.resolve({ endpoint: activeEndpoint, health: lastHealth });
  }
  if (!readyPromise) {
    readyPromise = (async () => {
      for (const endpoint of API_ENDPOINTS) {
        const health = await probeEndpoint(endpoint);
        if (health) {
          activeEndpoint = endpoint;
          lastHealth = health;
          return { endpoint, health };
        }
      }
      readyPromise = null; // allow a later retry (e.g. the Retry button)
      throw new ApiError(offlineMessage(), null);
    })();
  }
  return readyPromise;
}

/** Forget the pinned endpoint so the next call re-probes everything. */
export function resetApiConnection(): void {
  activeEndpoint = null;
  readyPromise = null;
}

/* ------------------------------------------------------------- public API */

/** GET /health — resolve (or re-resolve) a working endpoint and its status. */
export async function fetchApiStatus(): Promise<ApiStatus> {
  return ensureApiReady();
}

/** POST /predict — get the estimated price for a property. Never GET. */
export async function predictPrice(request: PredictionRequest): Promise<PredictionResponse> {
  let endpoint: ApiEndpoint;
  try {
    endpoint = (await ensureApiReady()).endpoint;
  } catch (error) {
    throw error instanceof ApiError ? error : new ApiError(getErrorMessage(error), error);
  }

  try {
    return await postPredict(endpoint, request);
  } catch (error) {
    if (!isNetworkError(error)) throw toApiError(error, endpoint);
    // The pinned endpoint dropped (redeploy, cold restart, flaky network).
    // Re-probe every candidate and fail over before giving up.
    resetApiConnection();
    try {
      const retryEndpoint: ApiEndpoint = (await ensureApiReady()).endpoint;
      return await postPredict(retryEndpoint, request);
    } catch (retryError) {
      throw toApiError(retryError, activeEndpoint ?? endpoint);
    }
  }
}

async function postPredict(
  endpoint: ApiEndpoint,
  request: PredictionRequest,
): Promise<PredictionResponse> {
  try {
    const { data } = await clientFor(endpoint.baseUrl).request<PredictionResponse>({
      url: "/predict",
      method: "POST",
      data: request,
    });
    return data;
  } catch (error) {
    throw toApiError(error, endpoint);
  }
}

/* ------------------------------------------------------------------ errors */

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

function toApiError(error: unknown, endpoint: ApiEndpoint): ApiError {
  if (error instanceof ApiError) return error;
  return new ApiError(describeAxiosError(error, endpoint), error);
}

/** Extract the most useful message from any thrown error. */
export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (axios.isAxiosError(error)) {
    return describeAxiosError(error, API_ENDPOINTS[0]);
  }
  if (error instanceof Error) return error.message;
  return "Unexpected error — please try again.";
}

function describeAxiosError(error: unknown, endpoint: ApiEndpoint): string {
  if (!axios.isAxiosError(error) || !error.response) {
    return (
      `Cannot reach the prediction API at ${endpoint.baseUrl}. ` +
      "Check VITE_API_BASE_URL / API_BASE_URL and confirm the backend deployment is healthy."
    );
  }

  const { status, data } = error.response as {
    status: number;
    data?: ApiErrorBody;
  };

  if (status === 404 && endpoint.baseUrl === PROXY_BASE_URL) {
    return (
      "The same-origin /api proxy returned 404. Set VITE_API_BASE_URL to the public " +
      "HTTPS URL of the deployed FastAPI service on Vercel and redeploy."
    );
  }

  if (status === 405) {
    return (
      "405 Method Not Allowed: the prediction endpoint only accepts POST. " +
      "The form already sends POST /predict — this usually means a Vercel " +
      "rewrite sent the request to a static file. Set API_BASE_URL on Vercel " +
      "to the FastAPI origin and keep /api out of the SPA catch-all."
    );
  }

  if (status === 422 && data?.detail) {
    if (typeof data.detail === "string") return data.detail;
    return data.detail
      .map((item) => {
        const field = item.loc.filter((part) => typeof part === "string").join(".");
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .join("; ");
  }

  if (typeof data?.detail === "string") return data.detail;
  return `Request failed with status ${status}.`;
}
