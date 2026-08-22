/**
 * Same-origin Vercel proxy for the FastAPI service.
 *
 * The previous catch-all rewrite sent every path — including POST /predict —
 * to static index.html. Vercel then responds with 405 Method Not Allowed
 * because static files only accept GET/HEAD.
 *
 * This function is the /api/* target. It forwards the original HTTP method
 * (POST for /predict, GET for /health) and never follows redirects that
 * would downgrade POST to GET.
 *
 * Set API_BASE_URL (preferred) or VITE_API_BASE_URL on the Vercel project
 * to the FastAPI origin, e.g. https://your-service.up.railway.app
 */

const PREDICT_METHODS = new Set(["POST", "OPTIONS"]);
const HEALTH_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function backendOrigin() {
  const raw = process.env.API_BASE_URL || process.env.VITE_API_BASE_URL || "";
  return raw.trim().replace(/\/+$/, "");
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
  const qIndex = url.indexOf("?");
  return qIndex === -1 ? "" : url.slice(qIndex);
}

async function readUpstream(upstream) {
  const text = await upstream.text();
  const contentType = upstream.headers.get("content-type") || "application/json";
  return { text, contentType, status: upstream.status, headers: upstream.headers };
}

function send(res, { status, contentType, text, headers }) {
  res.status(status);
  res.setHeader("Content-Type", contentType);
  res.setHeader("Allow", "GET, POST, OPTIONS");
  const allowOrigin = headers?.get?.("access-control-allow-origin");
  if (allowOrigin) {
    res.setHeader("Access-Control-Allow-Origin", allowOrigin);
  }
  res.send(text);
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
    res.setHeader("Allow", "POST, OPTIONS");
    res.status(405).json({
      detail: `Method ${method} not allowed. POST JSON to /api/predict (or /predict).`,
    });
    return;
  }
  if (resource === "health" && !HEALTH_METHODS.has(method)) {
    res.setHeader("Allow", "GET, OPTIONS");
    res.status(405).json({
      detail: `Method ${method} not allowed. Use GET /api/health.`,
    });
    return;
  }

  const origin = backendOrigin();
  if (!origin) {
    res.status(503).json({
      detail:
        "Set API_BASE_URL on Vercel to the public HTTPS origin of the FastAPI service (no /predict suffix), then redeploy.",
    });
    return;
  }

  const target = `${origin}/${segments.join("/")}${searchString(req.url || "")}`;
  const headers = { Accept: "application/json" };
  const init = { method, headers, redirect: "manual" };

  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (req.body !== undefined && req.body !== null && req.body !== "") {
      init.body = typeof req.body === "string" ? req.body : JSON.stringify(req.body);
    }
  }

  try {
    let upstream = await fetch(target, init);

    // Re-issue the SAME method against a slash redirect. Never let a 301/302
    // turn POST /predict into GET /predict/ (that is a classic 405).
    if ([301, 302, 303, 307, 308].includes(upstream.status)) {
      const location = upstream.headers.get("location");
      if (location) {
        const followMethod = upstream.status === 303 ? method : method;
        upstream = await fetch(location, { ...init, method: followMethod, redirect: "manual" });
      }
    }

    send(res, await readUpstream(upstream));
  } catch (error) {
    res.status(502).json({
      detail: `Could not reach FastAPI at ${origin}: ${error instanceof Error ? error.message : String(error)}`,
    });
  }
}
