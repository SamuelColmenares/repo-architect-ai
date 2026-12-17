/**
 * Declares Vite client types and application environment variables.
 */

/// <reference types="vite/client" />

/** Environment variables exposed by Vite to the frontend application. */
interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
}

/** Vite metadata attached to imported frontend modules. */
interface ImportMeta {
  readonly env: ImportMetaEnv;
}
