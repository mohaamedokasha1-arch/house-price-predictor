import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite configuration for the House Price Prediction frontend.
// The dev server runs on port 5173 (the origin whitelisted by the FastAPI CORS
// middleware), and the API base URL is injected from VITE_API_BASE_URL.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    // Accept requests whose Host header comes from a workspace preview tunnel
    // (used by this project's live preview; harmless for local development).
    allowedHosts: [".e2b.app"],
    // Same-origin API proxy: the browser calls /api/* on THIS origin and Vite
    // forwards to the FastAPI backend. This avoids cross-origin CORS and
    // secondary preview hosts entirely (see frontend/.env).
    proxy: {
      "/api": {
        target: process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  preview: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
