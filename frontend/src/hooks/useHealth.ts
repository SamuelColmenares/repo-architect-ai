/**
 * Tracks API and Ollama health from the FastAPI health endpoint.
 */

import { useEffect, useState } from "react";

import { apiUrl } from "../lib/api";

/** Shape returned by the backend health endpoint. */
export interface HealthStatus {
  api: boolean;
  ollamaAvailable: boolean;
  state: "loading" | "healthy" | "degraded" | "offline";
}

const INITIAL_STATUS: HealthStatus = {
  api: false,
  ollamaAvailable: false,
  state: "loading",
};

/**
 * Polls the health endpoint and exposes a normalized connectivity state.
 */
export function useHealth(): HealthStatus {
  const [status, setStatus] = useState<HealthStatus>(INITIAL_STATUS);

  useEffect(() => {
    let active = true;

    const loadHealth = async () => {
      try {
        const response = await fetch(apiUrl("/api/health"), {
          cache: "no-store",
        });
        if (!response.ok) {
          throw new Error(`Health request failed with ${response.status}.`);
        }
        const body = (await response.json()) as {
          api?: boolean;
          ollama_available?: boolean;
        };
        if (!active) {
          return;
        }
        const api = body.api === true;
        const ollamaAvailable = body.ollama_available === true;
        setStatus({
          api,
          ollamaAvailable,
          state: api && ollamaAvailable ? "healthy" : "degraded",
        });
      } catch {
        if (active) {
          setStatus({ api: false, ollamaAvailable: false, state: "offline" });
        }
      }
    };

    void loadHealth();
    const interval = window.setInterval(() => void loadHealth(), 10_000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  return status;
}
