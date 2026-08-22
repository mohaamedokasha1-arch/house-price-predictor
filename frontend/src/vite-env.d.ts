/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Public HTTPS URL of the deployed FastAPI service (no trailing slash). */
  readonly VITE_API_BASE_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
