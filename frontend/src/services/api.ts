/**
 * Provides typed access to FastAPI JSON endpoints and the incremental SSE stream.
 */

import { apiUrl } from "../lib/api";
import type {
  ApiErrorPayload,
  ChatCreateRequest,
  ChatDetailResponse,
  ChatMessageRequest,
  ChatSession,
  HealthResponse,
  KnowledgeDocumentsResponse,
  KnowledgeUploadResponse,
  OptionalCapability,
  ProposalOptionalsResponse,
  GeneratedRepository,
  RulesResponse,
  StreamEvent,
} from "../types/api";

/** Describes an HTTP failure while preserving the backend's structured detail. */
export class ApiError extends Error {
  status: number;
  detail: ApiErrorPayload["detail"];

  /**
   * Creates a typed API error from a response payload.
   */
  constructor(message: string, status: number, detail: ApiErrorPayload["detail"]) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.ok) {
    return (await response.json()) as T;
  }
  let detail: ApiErrorPayload["detail"] = `Error HTTP ${response.status}`;
  try {
    const payload = (await response.json()) as ApiErrorPayload;
    detail = payload.detail;
  } catch {
    detail = response.statusText || detail;
  }
  const message = typeof detail === "string" ? detail : detail.message;
  throw new ApiError(message, response.status, detail);
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers: {
      Accept: "application/json",
      ...init?.headers,
    },
  });
  return parseResponse<T>(response);
}

/**
 * Reads API, SQLite, document, and Ollama health.
 */
export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/api/health");
}

/**
 * Reads the architecture rules and metaprompts.
 */
export function getRules(): Promise<RulesResponse> {
  return requestJson<RulesResponse>("/api/rules");
}

/**
 * Reads the generated repository catalog.
 */
export function getRepositories(): Promise<GeneratedRepository[]> {
  return requestJson<GeneratedRepository[]>("/api/repositories");
}

/**
 * Reads knowledge documents and aggregate catalog metrics.
 */
export function getKnowledgeDocuments(): Promise<KnowledgeDocumentsResponse> {
  return requestJson<KnowledgeDocumentsResponse>("/api/knowledge/documents");
}

/**
 * Uploads one PDF or Markdown document for indexing.
 */
export function uploadKnowledgeDocument(file: File): Promise<KnowledgeUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return requestJson<KnowledgeUploadResponse>("/api/knowledge/upload", {
    method: "POST",
    body: formData,
  });
}

/**
 * Reads all chat sessions ordered by latest update.
 */
export function getChats(): Promise<ChatSession[]> {
  return requestJson<ChatSession[]>("/api/chats");
}

/**
 * Creates a chat session with an optional display title.
 */
export function createChat(request: ChatCreateRequest = {}): Promise<ChatSession> {
  return requestJson<ChatSession>("/api/chats", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

/**
 * Reads session messages, proposal, memory, and persisted agent traces.
 */
export function getChatDetail(sessionId: string): Promise<ChatDetailResponse> {
  return requestJson<ChatDetailResponse>(`/api/chats/${encodeURIComponent(sessionId)}`);
}

/**
 * Updates optional capabilities in the active proposal.
 */
export function updateProposalOptionals(
  sessionId: string,
  excludedOptionals: OptionalCapability[],
): Promise<ProposalOptionalsResponse> {
  return requestJson<ProposalOptionalsResponse>(
    `/api/chats/${encodeURIComponent(sessionId)}/proposal/optionals`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ excluded_optionals: excludedOptionals }),
    },
  );
}

function parseSseBlock(block: string): StreamEvent | null {
  const data = block
    .split(/\r?\n/)
    .filter((line) => line.startsWith("data:"))
    .map((line) => line.slice(5).trimStart())
    .join("\n");
  if (!data) {
    return null;
  }
  return JSON.parse(data) as StreamEvent;
}

/**
 * Streams a POST chat request and invokes the callback for every SSE event.
 */
export async function streamChatMessage(
  sessionId: string,
  request: ChatMessageRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(
    apiUrl(`/api/chats/${encodeURIComponent(sessionId)}/message/stream`),
    {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(request),
      signal,
    },
  );
  if (!response.ok) {
    await parseResponse<never>(response);
  }
  if (!response.body) {
    throw new Error("El backend no devolvió un flujo SSE legible.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event = parseSseBlock(block);
      if (event) {
        onEvent(event);
      }
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) {
    const event = parseSseBlock(buffer);
    if (event) {
      onEvent(event);
    }
  }
}
