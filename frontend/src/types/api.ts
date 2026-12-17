/**
 * Defines strict contracts for the FastAPI responses consumed by the client.
 */

/** Supported optional capabilities offered by the architecture rules. */
export type OptionalCapability =
  | "docker"
  | "ci_cd"
  | "linter_formatter"
  | "testing"
  | "openapi";

/** Supported repository topology values. */
export type Topology = "monorepo" | "multirepo";

/** Chat message roles persisted by the backend. */
export type ChatRole = "user" | "assistant";

/** Agent identifiers emitted by the orchestration stream. */
export type AgentStep = "analizador" | "recuperador" | "generador" | "evaluador";

/** Health response returned by GET /api/health. */
export interface HealthResponse {
  status: string;
  api: boolean;
  sqlite: boolean;
  documents: number;
  ollama_available: boolean;
}

/** SQLite document metadata returned by knowledge endpoints. */
export interface KnowledgeDocument {
  id: number;
  filename: string;
  file_type: string;
  sha256: string;
  pages: number | null;
  chunks_count: number;
  total_chars: number;
  status: string;
  created_at: string;
}

/** Response returned by GET /api/knowledge/documents. */
export interface KnowledgeDocumentsResponse {
  documents: KnowledgeDocument[];
  total_documents: number;
  total_chunks: number;
  total_pages: number;
}

/** Response returned by POST /api/knowledge/upload. */
export interface KnowledgeUploadResponse {
  document: KnowledgeDocument;
}

/** Duplicate-document details embedded in FastAPI error responses. */
export interface DuplicateDocumentDetail {
  message: string;
  document: KnowledgeDocument;
}

/** Backend error payload accepted by the API client. */
export interface ApiErrorPayload {
  detail: string | DuplicateDocumentDetail | GenerateRepositoryFailure;
}

/** One named prompt file returned by GET /api/rules. */
export interface PromptDocument {
  filename: string;
  content: string;
}

/** Response returned by GET /api/rules. */
export interface RulesResponse {
  obligatorias: PromptDocument;
  opcionales: PromptDocument;
  metaprompts: PromptDocument[];
}

/** Generated repository row returned by GET /api/repositories. */
export interface GeneratedRepository {
  id: number;
  session_id: string | null;
  repo_name: string;
  topology: Topology;
  technologies_json: string;
  excluded_optionals_json: string;
  local_path: string;
  github_url: string | null;
  status: "published" | "local_only" | "github_error" | string;
  created_at: string;
}

/** Chat session row returned by the backend. */
export interface ChatSession {
  id: string;
  title: string;
  memory_summary: string;
  last_proposal_json: string | null;
  created_at: string;
  updated_at: string;
}

/** Chat message row returned by GET /api/chats/{session_id}. */
export interface ChatMessage {
  id: number;
  session_id: string;
  role: ChatRole;
  content: string;
  created_at: string;
}

/** Evaluator output attached to a completed proposal. */
export interface ProposalEvaluation {
  aprobado: boolean;
  puntaje: number;
  observaciones: string[];
  correcciones: string[];
}

/** Structured proposal persisted by the orchestrator. */
export interface ArchitectureProposal {
  respuesta_usuario: string;
  topologia?: Topology | "";
  justificacion_topologia?: string;
  nombre_repositorio?: string;
  tecnologias?: string[];
  opcionales_incluidas?: OptionalCapability[];
  arbol_archivos?: string[];
  metadatos_service_catalog?: Record<string, unknown>;
  evaluacion?: ProposalEvaluation;
  source_type?: "rag" | "llm_fallback" | "policy" | "clarification";
  excluded_optionals?: OptionalCapability[];
  requiere_aclaracion?: boolean;
  preguntas_faltantes?: string[];
}

/** SQLite agent trace with its decoded JSON payload. */
export interface AgentTrace {
  id: number;
  session_id: string;
  message_id: number | null;
  agent_name: AgentStep;
  iteration: number;
  source_type: string;
  payload_json: string;
  duration_ms: number;
  created_at: string;
  payload: Record<string, unknown>;
}

/** Full session response returned by GET /api/chats/{session_id}. */
export interface ChatDetailResponse {
  session: ChatSession;
  messages: ChatMessage[];
  memory_summary: string;
  last_proposal_json: ArchitectureProposal | null;
  agent_traces: AgentTrace[];
}

/** Request body accepted by POST /api/chats. */
export interface ChatCreateRequest {
  title?: string | null;
}

/** Request body accepted by the chat stream endpoint. */
export interface ChatMessageRequest {
  message: string;
  excluded_optionals: OptionalCapability[];
}

/** Request body accepted by the optional-capability patch endpoint. */
export interface ProposalOptionalsRequest {
  excluded_optionals: OptionalCapability[];
}

/** Response returned when optional capabilities are updated. */
export interface ProposalOptionalsResponse {
  proposal: ArchitectureProposal;
}

/** Request body accepted by POST /api/chats/{session_id}/generate. */
export interface GenerateRepositoryRequest {
  repo_name?: string;
  excluded_optionals: OptionalCapability[];
  publish_to_github: boolean;
  private_repo: boolean;
}

/** Successful or partially successful repository generation response. */
export interface GenerateRepositoryResponse {
  repo_name: string;
  local_path: string;
  github_url: string | null;
  status: "published" | "local_only" | "github_error";
  files_created: string[];
  catalog_info_yaml: string;
}

/** Structured detail returned when GitHub publication fails after local generation. */
export interface GenerateRepositoryFailure extends GenerateRepositoryResponse {
  message: string;
  error_code?: string;
  logs?: string[];
}

/** One knowledge fragment emitted by the retriever. */
export interface RetrievalChunk {
  chunk_id: string;
  filename: string;
  page: number;
  chunk_index: number;
  score: number;
  text_preview: string;
  text: string;
}

/** RAG retrieval evidence emitted by the recuperador step. */
export interface RetrievalResult {
  query: string;
  source_type: "rag" | "llm_fallback";
  threshold: number;
  best_score: number;
  embedding_sample: number[];
  embedding_dimension: number;
  chunks: RetrievalChunk[];
  selected_chunks?: RetrievalChunk[];
}

/** Enriched structured payload emitted by one completed agent step. */
export interface VerboseAgentPayload {
  iteration?: number;
  proceso?: string | Record<string, unknown>;
  analisis?: string | Record<string, unknown>;
  respuesta_modelo?: Record<string, unknown>;
  duration_ms?: number;
  origen?: "rag" | "llm_fallback";
  embedding_info?: {
    dimension: number;
    muestra: number[];
  };
  chunks_recuperados?: Array<{
    source_file: string;
    page: number;
    similarity: number;
    chunk_id: string;
    text: string;
  }>;
}

/** Browser-memory agent step and iteration within one user interaction. */
export interface VerboseAgentRun {
  key: string;
  step: AgentStep;
  iteration: number;
  status: "running" | "completed";
  proceso?: string | Record<string, unknown>;
  analisis?: string | Record<string, unknown>;
  respuesta_modelo: Record<string, unknown>;
  duration_ms?: number;
}

/** Browser-memory RAG result isolated to one user interaction. */
export interface VerboseRagResult {
  consulta_rag_en: string;
  origen: "rag" | "llm_fallback";
  embedding_info: {
    dimension: number;
    muestra: number[];
  };
  chunks_recuperados: Array<{
    source_file: string;
    page: number;
    similarity: number;
    chunk_id: string;
    text: string;
  }>;
  resumen_evidencia: string;
}

/** Complete verbose history for one user interaction, retained only in React. */
export interface VerboseInteractionRun {
  runId: string;
  runNumber: number;
  timestamp: string;
  userMessage: string;
  status: "running" | "completed" | "error";
  agents: VerboseAgentRun[];
  ragResult?: VerboseRagResult;
  errorMessage?: string;
}

/** Browser-memory verbose histories keyed by backend chat session identifier. */
export type VerboseRunsBySession = Record<string, VerboseInteractionRun[]>;

/** Live event produced for an orchestrated agent transition. */
export interface AgentStreamEvent {
  event: "agent_event";
  step: AgentStep;
  status: "started" | "completed" | "retrieval_completed";
  iteration: number;
  payload: VerboseAgentPayload;
}

/** Final event produced when the orchestration and persistence complete. */
export interface DoneStreamEvent {
  event: "done";
  source_type: string;
  proposal: ArchitectureProposal;
  memory_summary: string;
  message?: string;
}

/** Error event produced when orchestration fails. */
export interface ErrorStreamEvent {
  event: "error";
  error_type?: string;
  message: string;
}

/** Union of event payloads accepted from the SSE stream. */
export type StreamEvent = AgentStreamEvent | DoneStreamEvent | ErrorStreamEvent;
