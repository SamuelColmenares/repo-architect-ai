/**
 * Provides a shared base URL for frontend API requests.
 */

/**
 * Resolves an absolute or proxy-relative URL for an API endpoint.
 */
export function apiUrl(path: string): string {
  const baseUrl = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/$/, "") ?? "";
  return `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
}
