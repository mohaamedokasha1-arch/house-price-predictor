/**
 * Same-origin Vercel proxy for the FastAPI service.
 *
 * The old catch-all rewrite sent every path — including POST /predict — to the
 * static index.html. Vercel then responded with 405 Method Not Allowed because
 * static files only accept GET/HEAD. This serverless function is the /api/*
 * target instead: it forwards the original HTTP method (POST for /predict, GET
 * for /health) and never follows redirects that would downgrade POST to GET.
 *
 * Configuration (Vercel → Settings → Environment Variables):
 *   API_BASE_URL      (preferred) public HTTPS origin of the FastAPI service,
 *                     e.g. https://house-price-predictor-api.onrender.com
 *   VITE_API_BASE_URL (fallback)  used when API_BASE_URL is not set
 *
 * Common paste mistakes are auto-corrected: trailing slashes and stray
 * /predict, /health, /docs or /api suffixes are stripped from the origin.
 *
 * NOTE: keep this file in sync with frontend/api/[...path].js — the copy exists
 * so a Vercel project rooted at frontend/ deploys the exact same proxy.
 */

const PREDICT_METHODS = new Set(["POST", "OPTIONS"]);
const HEALTH_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
const STRIP_SUFFIXES = ["/predict", "/health", "/docs", "/openapi.json", "/api"];

function backendOrigin() {
  const raw = process.env.API_BASE_URL || process.env.VITE_API_BASE_URL || "";
  let origin = raw.trim();
  if (!origin) return "";
  origin = origin.replace(/\/+$/, "");
  if (/^https?:\/\//i.test(origin)) {
    for (const suffix of STRIP_SUFFIXES) {
      const pattern = new RegExp(`${suffix}/?$`, "i");
      let previous;
      do {
        previous = origin;
        origin = origin.replace(pattern, "");
      } while (origin !== previous);
    }
  }
  return origin;
}

function pathSegments(query) {
  if (Array.isArray(query.path)) {
    return query.path.filter(Boolean);
  }
  if (typeof query.path === "string" && query.path) {
    return [query.path];
  }
  return [];
}

function searchString(url) {
  const qIndex = String(url || "").indexOf("?");
  return qIndex === -1 ? "" : String(url).slice(qIndex);
}

function serializeBody(body) {
  if (body === undefined || body === null || body === "") return undefined;
  if (typeof body === "string") return body;
  if (Buffer.isBuffer(body)) return body;
  return JSON.stringify(body);
}

function applyCors(res, upstreamHeaders) {
  const allowOrigin =
    upstreamHeaders?.get?.("access-control-allow-origin") || "*";
  res.setHeader("Access-Control-Allow-Origin", allowOrigin);
}

export default async function handler(req, res) {
  const method = String(req.method || "GET").toUpperCase();
  const segments = pathSegments(req.query);
  const resource = (segments[0] || "").toLowerCase();

  if (method === "OPTIONS") {
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    res.setHeader("Access-Control-Allow-Headers", "Content-Type, Accept");
    res.setHeader("Allow", "GET, POST, OPTIONS");
    res.status(204).end();
    return;
  }

  // Fail fast with a real 405 (and Allow header) instead of letting a
  // mis-routed GET /predict fall through to a static file.
  if (resource === "predict" && !PREDICT_METHODS.has(method)) {
    applyCors(res);
    res.setHeader("Allow", "POST, OPTIONS");
    res.status(405).json({
      detail: `Method ${method} not allowed. POST JSON to /api/predict (or /predict).`,
    });
    return;
  }
  if (resource === "health" && !HEALTH_METHODS.has(method)) {
    applyCors(res);
    res.setHeader("Allow", "GET, OPTIONS");
    res.status(405).json({
      detail: `Method ${method} not allowed. Use GET /api/health.`,
    });
    return;
  }

  const origin = backendOrigin();
  if (!origin) {
    applyCors(res);
    res.status(503).json({
      detail:
        "Set API_BASE_URL (or VITE_API_BASE_URL) on Vercel to the public HTTPS " +
        "origin of the FastAPI service (no /predict suffix), then redeploy.",
    });
    return;
  }

  const target = `${origin}/${segments.join("/")}${searchString(req.url)}`;
  const headers = { Accept: "application/json" };
  const init = { method, headers, redirect: "manual" };

  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    const body = serializeBody(req.body);
    if (body !== undefined) init.body = body;
  }

  try {
    let upstream = await fetch(target, init);

    // Re-issue against a redirect location WITHOUT letting a 301/302 turn
    // POST /predict into GET /predict/ (the classic 405). Per RFC 7231 only
    // 303 changes the method (to GET); 307/308 must preserve it.
    if ([301, 302, 303, 307, 308].includes(upstream.status)) {
      const location = upstream.headers.get("location");
      if (location) {
        const followMethod = upstream.status === 303 && method === "POST" ? "GET" : method;
        upstream = await fetch(location, { ...init, method: followMethod, redirect: "manual" });
      }
    }

    const text = await upstream.text();
    const contentType = upstream.headers.get("content-type") || "application/json";

    applyCors(res, upstream.headers);
    res.setHeader("Content-Type", contentType);
    res.setHeader("Allow", "GET, POST, OPTIONS");
    res.status(upstream.status).send(text);
  } catch (error) {
    applyCors(res);
    res.status(502).json({
      detail: `Could not reach FastAPI at ${origin}: ${
        error instanceof Error ? error.message : String(error)
      }`,
    });
  }
}
