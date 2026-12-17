/**
 * Implements the multi-agent architecture chat, proposal editor, and live observability.
 */

import {
  Alert,
  Button,
  Card,
  Checkbox,
  CheckboxGroup,
  Chip,
  Disclosure,
  Input,
  Label,
  Modal,
  ScrollShadow,
  Separator,
  Spinner,
  Switch,
  Tabs,
  TextArea,
  Tooltip,
} from "@heroui/react";
import {
  Bot,
  Box,
  Check,
  FileJson,
  FolderTree,
  GitBranch,
  Github,
  MessageSquarePlus,
  Send,
  Sparkles,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import {
  ApiError,
  createChat,
  generateRepository,
  getChatDetail,
  getChats,
  streamChatMessage,
  updateProposalOptionals,
} from "../services/api";
import { VerbosePanel } from "../components/VerbosePanel";
import type {
  ArchitectureProposal,
  ChatDetailResponse,
  ChatMessage,
  ChatSession,
  GenerateRepositoryFailure,
  GenerateRepositoryResponse,
  OptionalCapability,
  StreamEvent,
  VerboseAgentPayload,
  VerboseRunsBySession,
} from "../types/api";

const OPTIONALS: readonly { value: OptionalCapability; label: string }[] = [
  { value: "docker", label: "Docker" },
  { value: "ci_cd", label: "CI/CD" },
  { value: "linter_formatter", label: "Linter y formatter" },
  { value: "testing", label: "Testing" },
  { value: "openapi", label: "OpenAPI" },
] as const;

type StructuredProposal = ArchitectureProposal &
  Required<
    Pick<
      ArchitectureProposal,
      | "topologia"
      | "justificacion_topologia"
      | "nombre_repositorio"
      | "tecnologias"
      | "opcionales_incluidas"
      | "arbol_archivos"
      | "metadatos_service_catalog"
    >
  >;

function isStructuredProposal(
  value: ArchitectureProposal | null,
): value is StructuredProposal {
  return Boolean(
    value &&
      value.source_type !== "clarification" &&
      value.requiere_aclaracion !== true &&
      value.topologia !== "" &&
      typeof value.justificacion_topologia === "string" &&
      typeof value.nombre_repositorio === "string" &&
      Array.isArray(value.tecnologias) &&
      Array.isArray(value.opcionales_incluidas) &&
      Array.isArray(value.arbol_archivos) &&
      isRecord(value.metadatos_service_catalog),
  );
}

function normalizeRepoName(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/-+/g, "-")
    .slice(0, 63)
    .replace(/^-+|-+$/g, "");
}

function isGenerationFailure(
  value: unknown,
): value is GenerateRepositoryFailure {
  if (!isRecord(value)) {
    return false;
  }
  return (
    typeof value.message === "string" &&
    (value.error_code === undefined || typeof value.error_code === "string") &&
    (value.logs === undefined ||
      (Array.isArray(value.logs) &&
        value.logs.every((item) => typeof item === "string"))) &&
    typeof value.repo_name === "string" &&
    typeof value.local_path === "string" &&
    typeof value.status === "string" &&
    Array.isArray(value.files_created) &&
    typeof value.catalog_info_yaml === "string"
  );
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("es", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function displayMessage(message: ChatMessage): string {
  if (message.role === "user") {
    return message.content;
  }
  try {
    const proposal = JSON.parse(message.content) as Partial<ArchitectureProposal>;
    return proposal.respuesta_usuario ?? message.content;
  } catch {
    return message.content;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Renders the full multi-agent chat workflow and architecture proposal.
 */
export function ChatPage(): React.ReactNode {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ChatDetailResponse | null>(null);
  const [message, setMessage] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [optionalsSaving, setOptionalsSaving] = useState(false);
  const [repoName, setRepoName] = useState("");
  const [publishToGitHub, setPublishToGitHub] = useState(true);
  const [privateRepo, setPrivateRepo] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generationResult, setGenerationResult] =
    useState<GenerateRepositoryResponse | GenerateRepositoryFailure | null>(null);
  const [verboseRunsBySession, setVerboseRunsBySession] =
    useState<VerboseRunsBySession>({});
  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const pendingAssistantTextRef = useRef("");
  const activeVerboseRunRef = useRef<{ sessionId: string; runId: string } | null>(
    null,
  );

  const proposal = detail?.last_proposal_json ?? null;
  const structuredProposal = isStructuredProposal(proposal) ? proposal : null;
  useEffect(() => {
    setRepoName(normalizeRepoName(structuredProposal?.nombre_repositorio ?? ""));
    setGenerationResult(null);
  }, [structuredProposal?.nombre_repositorio, activeSessionId]);

  const loadSession = useCallback(async (sessionId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await getChatDetail(sessionId);
      setActiveSessionId(sessionId);
      setDetail(response);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "No fue posible cargar el chat.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const initialize = async () => {
      try {
        const response = await getChats();
        if (!active) {
          return;
        }
        setSessions(response);
        if (response[0]) {
          await loadSession(response[0].id);
        } else {
          setIsLoading(false);
        }
      } catch (requestError) {
        if (active) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "No fue posible consultar los chats.",
          );
          setIsLoading(false);
        }
      }
    };
    void initialize();
    return () => {
      active = false;
      abortControllerRef.current?.abort();
    };
  }, [loadSession]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [detail?.messages.length]);

  const handleNewChat = async () => {
    setIsBusy(true);
    setError(null);
    try {
      const created = await createChat();
      setSessions((current) => [created, ...current]);
      setActiveSessionId(created.id);
      setDetail({
        session: created,
        messages: [],
        memory_summary: "",
        last_proposal_json: null,
        agent_traces: [],
      });
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "No fue posible crear el chat.",
      );
    } finally {
      setIsBusy(false);
    }
  };

  const handleStreamEvent = (event: StreamEvent) => {
    if (event.event === "error") {
      setError(event.message);
      setIsBusy(false);
      const activeRun = activeVerboseRunRef.current;
      if (activeRun) {
        setVerboseRunsBySession((current) => ({
          ...current,
          [activeRun.sessionId]: (current[activeRun.sessionId] ?? []).map((run) =>
            run.runId === activeRun.runId
              ? { ...run, status: "error", errorMessage: event.message }
              : run,
          ),
        }));
      }
      return;
    }
    if (event.event === "done") {
      const assistantText =
        event.proposal?.respuesta_usuario ?? event.message ?? "";
      pendingAssistantTextRef.current = assistantText;
      if (!assistantText) {
        return;
      }
      setDetail((current) =>
        current
          ? {
              ...current,
              memory_summary: event.memory_summary,
              last_proposal_json:
                event.source_type === "clarification" ? null : event.proposal,
              messages: current.messages.some(
                (item) =>
                  item.role === "assistant" &&
                  displayMessage(item) === assistantText,
              )
                ? current.messages
                : [
                    ...current.messages,
                    {
                      id: Date.now(),
                      session_id: current.session.id,
                      role: "assistant",
                      content: assistantText,
                      created_at: new Date().toISOString(),
                    },
                  ],
            }
          : current,
      );
      const activeRun = activeVerboseRunRef.current;
      if (activeRun) {
        setVerboseRunsBySession((current) => ({
          ...current,
          [activeRun.sessionId]: (current[activeRun.sessionId] ?? []).map((run) =>
            run.runId === activeRun.runId ? { ...run, status: "completed" } : run,
          ),
        }));
      }
      void getChats().then(setSessions).catch(() => undefined);
      return;
    }
    const activeRun = activeVerboseRunRef.current;
    if (!activeRun) {
      return;
    }
    const payload = event.payload as VerboseAgentPayload;
    const agentIteration = event.iteration || payload.iteration || 0;
    const agentKey = `${event.step}-${agentIteration}`;
    setVerboseRunsBySession((current) => ({
      ...current,
      [activeRun.sessionId]: (current[activeRun.sessionId] ?? []).map((run) => {
        if (run.runId !== activeRun.runId) {
          return run;
        }
        const existing = run.agents.find((agent) => agent.key === agentKey);
        const completed =
          event.status === "completed" || event.status === "retrieval_completed";
        const updatedAgent = {
          key: agentKey,
          step: event.step,
          iteration: agentIteration,
          status: completed ? "completed" as const : "running" as const,
          proceso: payload.proceso,
          analisis: payload.analisis,
          respuesta_modelo: payload.respuesta_modelo ?? {},
          duration_ms: payload.duration_ms,
        };
        const agents = existing
          ? run.agents.map((agent) =>
              agent.key === agentKey ? { ...agent, ...updatedAgent } : agent,
            )
          : [...run.agents, updatedAgent];
        const ragResult =
          event.step === "recuperador" && completed
            ? {
                consulta_rag_en: String(
                  typeof payload.proceso === "object"
                    ? payload.proceso.consulta_rag_en ?? ""
                    : "",
                ),
                origen:
                  payload.origen === "rag" ? ("rag" as const) : ("llm_fallback" as const),
                embedding_info: payload.embedding_info ?? {
                  dimension: 384,
                  muestra: [],
                },
                chunks_recuperados: payload.chunks_recuperados ?? [],
                resumen_evidencia: String(
                  typeof payload.analisis === "object"
                    ? payload.analisis.resumen_evidencia ?? ""
                    : "",
                ),
              }
            : run.ragResult;
        return { ...run, agents, ragResult };
      }),
    }));
  };

  const handleSend = async () => {
    const cleanMessage = message.trim();
    if (!cleanMessage || isBusy) {
      return;
    }
    let sessionId = activeSessionId;
    if (!sessionId) {
      try {
        const created = await createChat();
        sessionId = created.id;
        setSessions((current) => [created, ...current]);
        setActiveSessionId(created.id);
        setDetail({
          session: created,
          messages: [],
          memory_summary: "",
          last_proposal_json: null,
          agent_traces: [],
        });
      } catch (requestError) {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible crear el chat.",
        );
        return;
      }
    }
    const now = new Date().toISOString();
    const runId =
      typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    const runNumber = (verboseRunsBySession[sessionId]?.length ?? 0) + 1;
    activeVerboseRunRef.current = { sessionId, runId };
    setVerboseRunsBySession((current) => ({
      ...current,
      [sessionId]: [
        {
          runId,
          runNumber,
          timestamp: now,
          userMessage: cleanMessage,
          status: "running",
          agents: [],
        },
        ...(current[sessionId] ?? []),
      ],
    }));
    setDetail((current) =>
      current
        ? {
            ...current,
            messages: [
              ...current.messages,
              {
                id: Date.now(),
                session_id: sessionId as string,
                role: "user",
                content: cleanMessage,
                created_at: now,
              },
            ],
          }
        : current,
    );
    setMessage("");
    setIsBusy(true);
    setError(null);
    const controller = new AbortController();
    abortControllerRef.current = controller;
    try {
      await streamChatMessage(
        sessionId,
        {
          message: cleanMessage,
          excluded_optionals: proposal?.excluded_optionals ?? [],
        },
        handleStreamEvent,
        controller.signal,
      );
      const refreshed = await getChatDetail(sessionId);
      if (refreshed.session.id === sessionId) {
        const pendingAssistantText = pendingAssistantTextRef.current.trim();
        const hasPendingAssistant = refreshed.messages.some(
          (item) =>
            item.role === "assistant" &&
            displayMessage(item) === pendingAssistantText,
        );
        setDetail(
          pendingAssistantText && !hasPendingAssistant
            ? {
                ...refreshed,
                messages: [
                  ...refreshed.messages,
                  {
                    id: Date.now(),
                    session_id: sessionId,
                    role: "assistant",
                    content: pendingAssistantText,
                    created_at: new Date().toISOString(),
                  },
                ],
              }
            : refreshed,
        );
      }
      pendingAssistantTextRef.current = "";
    } catch (requestError) {
      const activeRun = activeVerboseRunRef.current;
      if (activeRun && !controller.signal.aborted) {
        const failureMessage =
          requestError instanceof Error
            ? requestError.message
            : "No fue posible completar la ejecución.";
        setVerboseRunsBySession((current) => ({
          ...current,
          [activeRun.sessionId]: (current[activeRun.sessionId] ?? []).map((run) =>
            run.runId === activeRun.runId
              ? { ...run, status: "error", errorMessage: failureMessage }
              : run,
          ),
        }));
      }
      if (!controller.signal.aborted) {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible completar la solicitud.",
        );
      }
    } finally {
      if (!controller.signal.aborted) {
        setIsBusy(false);
      }
    }
  };

  const handleMessageKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSend();
    }
  };

  const handleOptionalsChange = async (selected: string[]) => {
    if (!activeSessionId || !detail?.last_proposal_json) {
      return;
    }
    const previous = detail.last_proposal_json;
    const included = selected.filter((value): value is OptionalCapability =>
      OPTIONALS.some((optional) => optional.value === value),
    );
    const excluded = OPTIONALS.map((optional) => optional.value).filter(
      (value) => !included.includes(value),
    );
    setDetail((current) =>
      current?.last_proposal_json
        ? {
            ...current,
            last_proposal_json: {
              ...current.last_proposal_json,
              opcionales_incluidas: included,
              excluded_optionals: excluded,
            },
          }
        : current,
    );
    setOptionalsSaving(true);
    setError(null);
    try {
      const response = await updateProposalOptionals(activeSessionId, excluded);
      setDetail((current) =>
        current
          ? { ...current, last_proposal_json: response.proposal }
          : current,
      );
    } catch (requestError) {
      setDetail((current) =>
        current ? { ...current, last_proposal_json: previous } : current,
      );
      setError(
        requestError instanceof Error
          ? requestError.message
          : "No fue posible actualizar los opcionales.",
      );
    } finally {
      setOptionalsSaving(false);
    }
  };

  const handleGenerate = async () => {
    if (!activeSessionId || !structuredProposal || !repoName.trim() || isGenerating) {
      return;
    }
    setIsGenerating(true);
    setGenerationResult(null);
    setError(null);
    try {
      const result = await generateRepository(activeSessionId, {
        repo_name: normalizeRepoName(repoName),
        excluded_optionals: structuredProposal.excluded_optionals ?? [],
        publish_to_github: publishToGitHub,
        private_repo: privateRepo,
      });
      setRepoName(result.repo_name);
      setGenerationResult(result);
    } catch (requestError) {
      if (
        requestError instanceof ApiError &&
        isGenerationFailure(requestError.detail)
      ) {
        setGenerationResult(requestError.detail);
        setRepoName(requestError.detail.repo_name);
        setError(requestError.detail.message);
      } else {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible generar el repositorio.",
        );
      }
    } finally {
      setIsGenerating(false);
    }
  };

  const selectedOptionals =
    proposal?.opcionales_incluidas ?? OPTIONALS.map(({ value }) => value);

  return (
    <section className="animate-enter-soft -m-4 sm:-m-6 lg:-m-8">
      {error && (
        <Alert className="m-4 mb-0 sm:m-6 sm:mb-0 lg:m-8 lg:mb-0" status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>No fue posible completar la operación</Alert.Title>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}

      <div className="grid min-h-[calc(100vh-4rem)] xl:grid-cols-[16rem_minmax(0,1fr)_22rem]">
        <aside className="border-b border-line bg-panel p-4 xl:border-b-0 xl:border-r">
          <Button className="w-full" isPending={isBusy} onPress={() => void handleNewChat()}>
            <MessageSquarePlus aria-hidden="true" className="size-4" />
            Nuevo chat
          </Button>
          <div className="mt-4 flex gap-2 overflow-x-auto xl:block xl:space-y-1 xl:overflow-visible">
            {sessions.map((session) => (
              <button
                key={session.id}
                type="button"
                onClick={() => void loadSession(session.id)}
                className={`transition-interactive min-w-56 rounded-md border px-3 py-3 text-left xl:min-w-0 xl:w-full ${
                  activeSessionId === session.id
                    ? "border-brand bg-brand-soft text-brand"
                    : "border-transparent text-content-secondary hover:border-line hover:bg-panel-elevated hover:text-content"
                }`}
              >
                <span className="block truncate text-sm font-medium">{session.title}</span>
                <span className="mt-1 block text-xs opacity-80">{formatDate(session.updated_at)}</span>
              </button>
            ))}
            {!isLoading && sessions.length === 0 && (
              <p className="px-2 py-8 text-center text-sm text-content-secondary">
                No hay sesiones. Crea la primera arquitectura.
              </p>
            )}
          </div>
        </aside>

        <div className="flex min-w-0 flex-col border-b border-line bg-canvas xl:border-b-0 xl:border-r">
          <ScrollShadow className="min-h-[28rem] flex-1 px-4 py-6 sm:px-6" orientation="vertical">
            <div className="mx-auto max-w-3xl space-y-5">
              {isLoading ? (
                <div className="flex items-center justify-center py-20 text-content-secondary">
                  <Spinner className="mr-2" size="sm" />
                  Cargando sesión
                </div>
              ) : detail?.messages.length ? (
                detail.messages.map((item) => (
                  <article
                    key={item.id}
                    className={`animate-enter-soft flex ${
                      item.role === "user" ? "justify-end" : "justify-start"
                    }`}
                  >
                    <div
                      className={`max-w-[88%] rounded-lg border px-4 py-3 text-sm leading-6 ${
                        item.role === "user"
                          ? "border-brand bg-brand-soft text-content"
                          : "border-line bg-panel text-content"
                      }`}
                    >
                      <p className="whitespace-pre-wrap">{displayMessage(item)}</p>
                    </div>
                  </article>
                ))
              ) : (
                <div className="flex min-h-72 flex-col items-center justify-center text-center">
                  <div className="mb-4 flex size-12 items-center justify-center rounded-lg bg-brand-soft text-brand">
                    <Bot aria-hidden="true" className="size-6" />
                  </div>
                  <h2 className="text-lg font-semibold">Describe tu siguiente arquitectura</h2>
                  <p className="mt-2 max-w-md text-sm leading-6 text-content-secondary">
                    El flujo consultará las reglas, recuperará evidencia y validará una propuesta sin
                    lógica de negocio.
                  </p>
                </div>
              )}

              {structuredProposal && (
                <Card className="animate-enter-soft border border-line bg-panel" variant="secondary">
                  <Card.Header>
                    <div className="flex w-full items-start justify-between gap-4">
                      <div>
                        <Card.Title>Propuesta técnica validada</Card.Title>
                        <Card.Description>
                          Configuración generada por el flujo multiagente.
                        </Card.Description>
                      </div>
                      <Chip
                        color={structuredProposal.evaluacion?.aprobado ? "success" : "warning"}
                        variant="soft"
                      >
                        {structuredProposal.evaluacion?.aprobado ? "Aprobada" : "Pendiente"}
                      </Chip>
                    </div>
                  </Card.Header>
                  <Card.Content className="space-y-5">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="rounded-md bg-canvas p-4">
                        <p className="flex items-center gap-2 text-xs font-medium uppercase text-content-secondary">
                          <GitBranch aria-hidden="true" className="size-4" />
                          Topología
                        </p>
                        <p className="mt-2 font-mono text-sm font-semibold">
                          {structuredProposal.topologia || "Sin definir"}
                        </p>
                      </div>
                      <div className="rounded-md bg-canvas p-4">
                        <p className="flex items-center gap-2 text-xs font-medium uppercase text-content-secondary">
                          <Box aria-hidden="true" className="size-4" />
                          Repositorio
                        </p>
                        <p className="mt-2 truncate font-mono text-sm font-semibold">
                          {structuredProposal.nombre_repositorio || "Por definir"}
                        </p>
                      </div>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold">Justificación de topología</h3>
                      <p className="mt-2 text-sm leading-6 text-content-secondary">
                        {structuredProposal.justificacion_topologia}
                      </p>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold">Tecnologías validadas</h3>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {structuredProposal.tecnologias.map((technology) => (
                          <Chip key={technology} variant="soft">
                            {technology}
                          </Chip>
                        ))}
                      </div>
                    </div>

                    <Disclosure>
                      <Disclosure.Heading>
                        <Disclosure.Trigger className="flex w-full items-center justify-between rounded-md bg-canvas px-4 py-3 text-left text-sm font-medium">
                          <span className="flex items-center gap-2">
                            <FolderTree aria-hidden="true" className="size-4 text-brand" />
                            Árbol de archivos
                          </span>
                          <Disclosure.Indicator />
                        </Disclosure.Trigger>
                      </Disclosure.Heading>
                      <Disclosure.Content>
                        <Disclosure.Body className="mt-2 rounded-md bg-canvas p-4">
                          <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-xs leading-6 text-content-secondary">
                            {structuredProposal.arbol_archivos.join("\n")}
                          </pre>
                        </Disclosure.Body>
                      </Disclosure.Content>
                    </Disclosure>

                    <div className="rounded-md border border-line bg-canvas p-4">
                      <p className="flex items-center gap-2 text-sm font-semibold">
                        <FileJson aria-hidden="true" className="size-4 text-brand" />
                        Backstage Software Catalog
                      </p>
                      <pre className="mt-3 overflow-x-auto whitespace-pre-wrap font-mono text-xs leading-5 text-content-secondary">
                        {JSON.stringify(structuredProposal.metadatos_service_catalog, null, 2)}
                      </pre>
                    </div>

                    <CheckboxGroup
                      isDisabled={optionalsSaving}
                      value={[...selectedOptionals]}
                      onChange={(values) => void handleOptionalsChange([...values])}
                    >
                      <Label>Capacidades opcionales incluidas</Label>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        {OPTIONALS.map((optional) => (
                          <Checkbox key={optional.value} value={optional.value}>
                            <Checkbox.Content className="rounded-md border border-line bg-canvas px-3 py-2">
                              <Checkbox.Control>
                                <Checkbox.Indicator />
                              </Checkbox.Control>
                              <span className="text-sm">{optional.label}</span>
                            </Checkbox.Content>
                          </Checkbox>
                        ))}
                      </div>
                    </CheckboxGroup>
                    {optionalsSaving && (
                      <p className="flex items-center gap-2 text-xs text-content-secondary" role="status">
                        <Spinner size="sm" />
                        Actualizando propuesta
                      </p>
                    )}
                  </Card.Content>
                  <Card.Footer className="justify-end">
                    <Modal>
                      <Button isDisabled={optionalsSaving}>
                        <Sparkles aria-hidden="true" className="size-4" />
                        Confirmar y crear repositorio
                      </Button>
                      <Modal.Backdrop>
                        <Modal.Container>
                          <Modal.Dialog className="sm:max-w-xl">
                            <Modal.CloseTrigger />
                            <Modal.Header>
                              <Modal.Icon className="bg-brand-soft text-brand">
                                <Check className="size-5" />
                              </Modal.Icon>
                              <Modal.Heading>Confirmar configuración final</Modal.Heading>
                            </Modal.Header>
                            <Modal.Body className="space-y-4">
                              {generationResult ? (
                                <div className="space-y-4">
                                  <Alert
                                    status={
                                      generationResult.status === "published" ||
                                      generationResult.status === "local_only"
                                        ? "success"
                                        : "warning"
                                    }
                                  >
                                    <Alert.Indicator />
                                    <Alert.Content>
                                      <Alert.Title>
                                        {generationResult.status === "published"
                                          ? "Repositorio publicado"
                                          : generationResult.status === "local_only"
                                            ? "Scaffolding generado localmente"
                                            : "Scaffolding local creado; GitHub requiere atención"}
                                      </Alert.Title>
                                      <Alert.Description>
                                        {generationResult.repo_name}
                                      </Alert.Description>
                                      {"message" in generationResult && (
                                        <p className="mt-2 text-sm text-content-secondary">
                                          {generationResult.message}
                                        </p>
                                      )}
                                    </Alert.Content>
                                  </Alert>
                                  {"message" in generationResult && (
                                    <Alert status="danger">
                                      <Alert.Indicator />
                                      <Alert.Content>
                                        <Alert.Title>
                                          {generationResult.error_code ??
                                            "github_publish_error"}
                                        </Alert.Title>
                                        <Alert.Description>
                                          {generationResult.message}
                                        </Alert.Description>
                                      </Alert.Content>
                                    </Alert>
                                  )}
                                  {"logs" in generationResult &&
                                    generationResult.logs &&
                                    generationResult.logs.length > 0 && (
                                      <Disclosure>
                                        <Disclosure.Heading>
                                          <Disclosure.Trigger className="flex w-full items-center justify-between rounded-md bg-canvas px-4 py-3 text-left text-sm font-medium">
                                            Seguimiento técnico de publicación
                                            <Disclosure.Indicator />
                                          </Disclosure.Trigger>
                                        </Disclosure.Heading>
                                        <Disclosure.Content>
                                          <Disclosure.Body className="mt-2">
                                            <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md border border-line bg-canvas p-4 font-mono text-xs leading-5 text-content-secondary">
                                              {generationResult.logs.join("\n")}
                                            </pre>
                                          </Disclosure.Body>
                                        </Disclosure.Content>
                                      </Disclosure>
                                    )}
                                  <dl className="space-y-3 rounded-md bg-panel p-4 text-sm">
                                    <div>
                                      <dt className="text-content-secondary">Ruta local</dt>
                                      <dd className="mt-1 break-all font-mono text-xs">
                                        {generationResult.local_path}
                                      </dd>
                                    </div>
                                    <div>
                                      <dt className="text-content-secondary">GitHub</dt>
                                      <dd className="mt-1">
                                        {generationResult.github_url ? (
                                          <a
                                            className="inline-flex items-center gap-1 text-brand hover:underline"
                                            href={generationResult.github_url}
                                            rel="noreferrer"
                                            target="_blank"
                                          >
                                            <Github aria-hidden="true" className="size-4" />
                                            Abrir repositorio
                                          </a>
                                        ) : (
                                          "No publicado"
                                        )}
                                      </dd>
                                    </div>
                                  </dl>
                                  <div className="rounded-md border border-line bg-canvas p-4">
                                    <p className="text-sm font-semibold">
                                      {generationResult.files_created.length} archivos generados
                                    </p>
                                    <ScrollShadow
                                      className="mt-2 max-h-40 pr-2"
                                      orientation="vertical"
                                    >
                                      <ul className="space-y-1 font-mono text-xs text-content-secondary">
                                        {generationResult.files_created.map((path) => (
                                          <li key={path}>{path}</li>
                                        ))}
                                      </ul>
                                    </ScrollShadow>
                                  </div>
                                  <Disclosure>
                                    <Disclosure.Heading>
                                      <Disclosure.Trigger className="flex w-full items-center justify-between rounded-md bg-canvas px-4 py-3 text-left text-sm font-medium">
                                        catalog-info.yaml · Backstage Software Catalog
                                        <Disclosure.Indicator />
                                      </Disclosure.Trigger>
                                    </Disclosure.Heading>
                                    <Disclosure.Content>
                                      <Disclosure.Body>
                                        <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap rounded-md bg-canvas p-4 font-mono text-xs leading-5 text-content-secondary">
                                          {generationResult.catalog_info_yaml}
                                        </pre>
                                      </Disclosure.Body>
                                    </Disclosure.Content>
                                  </Disclosure>
                                </div>
                              ) : (
                                <div className="space-y-4">
                                  <p className="text-sm text-content-secondary">
                                    Revisa el nombre y los destinos de publicación.
                                  </p>
                                  <div className="space-y-2">
                                    <Label htmlFor="repo-name">Nombre del repositorio</Label>
                                    <Input
                                      aria-describedby="repo-name-help"
                                      className="font-mono"
                                      id="repo-name"
                                      maxLength={63}
                                      onChange={(event) =>
                                        setRepoName(normalizeRepoName(event.target.value))
                                      }
                                      value={repoName}
                                      variant="secondary"
                                    />
                                    <p
                                      className="text-xs text-content-secondary"
                                      id="repo-name-help"
                                    >
                                      Kebab-case, máximo 63 caracteres.
                                    </p>
                                  </div>
                                  <dl className="grid gap-3 rounded-md bg-panel p-4 text-sm sm:grid-cols-2">
                                    <div>
                                      <dt className="text-content-secondary">Topología</dt>
                                      <dd className="mt-1 font-mono font-medium">
                                        {structuredProposal.topologia}
                                      </dd>
                                    </div>
                                    <div>
                                      <dt className="text-content-secondary">Opcionales</dt>
                                      <dd className="mt-1">
                                        {structuredProposal.opcionales_incluidas.join(", ") ||
                                          "Ninguno"}
                                      </dd>
                                    </div>
                                    <div className="sm:col-span-2">
                                      <dt className="text-content-secondary">Tecnologías</dt>
                                      <dd className="mt-1">
                                        {structuredProposal.tecnologias.join(", ")}
                                      </dd>
                                    </div>
                                  </dl>
                                  <div className="space-y-3 rounded-md border border-line p-4">
                                    <Switch
                                      isSelected={publishToGitHub}
                                      onChange={setPublishToGitHub}
                                    >
                                      <Switch.Content>
                                        <Switch.Control>
                                          <Switch.Thumb />
                                        </Switch.Control>
                                        Publicar en GitHub
                                      </Switch.Content>
                                    </Switch>
                                    <Switch
                                      isDisabled={!publishToGitHub}
                                      isSelected={privateRepo}
                                      onChange={setPrivateRepo}
                                    >
                                      <Switch.Content>
                                        <Switch.Control>
                                          <Switch.Thumb />
                                        </Switch.Control>
                                        Repositorio privado
                                      </Switch.Content>
                                    </Switch>
                                  </div>
                                </div>
                              )}
                            </Modal.Body>
                            <Modal.Footer>
                              <Button slot="close" variant="tertiary">
                                Cerrar
                              </Button>
                              <Button
                                isDisabled={
                                  Boolean(generationResult) ||
                                  !repoName ||
                                  isGenerating
                                }
                                isPending={isGenerating}
                                onPress={() => void handleGenerate()}
                              >
                                {isGenerating
                                  ? "Generando repositorio"
                                  : "Confirmar y crear repositorio"}
                              </Button>
                            </Modal.Footer>
                          </Modal.Dialog>
                        </Modal.Container>
                      </Modal.Backdrop>
                    </Modal>
                  </Card.Footer>
                </Card>
              )}
              <div ref={messagesEndRef} />
            </div>
          </ScrollShadow>

          <div className="border-t border-line bg-panel p-4 sm:p-6">
            <div className="mx-auto flex max-w-3xl items-end gap-3">
              <TextArea
                aria-label="Mensaje para el agente arquitecto"
                className="min-h-20 flex-1 resize-none"
                disabled={isBusy}
                onChange={(event) => setMessage(event.target.value)}
                onKeyDown={handleMessageKeyDown}
                placeholder="Describe el producto, las restricciones y la pila objetivo…"
                value={message}
                variant="secondary"
              />
              <Tooltip delay={0}>
                <Button
                  aria-label="Enviar mensaje"
                  isDisabled={!message.trim() || isBusy}
                  isIconOnly
                  isPending={isBusy}
                  onPress={() => void handleSend()}
                  size="lg"
                >
                  {isBusy ? <Spinner size="sm" /> : <Send aria-hidden="true" className="size-5" />}
                </Button>
                <Tooltip.Content>Enter para enviar · Shift+Enter para salto de línea</Tooltip.Content>
              </Tooltip>
            </div>
          </div>
        </div>

        <aside className="min-w-0 bg-panel">
          <Tabs className="h-full" variant="secondary">
            <Tabs.ListContainer className="sticky top-16 z-10 bg-panel px-3 pt-3">
              <Tabs.List aria-label="Observabilidad del flujo" className="w-full">
                <Tabs.Tab id="execution" className="flex-1">
                  Ejecución en vivo (Verbose)
                  <Tabs.Indicator />
                </Tabs.Tab>
                <Tabs.Tab id="memory" className="flex-1">
                  Memoria activa
                  <Tabs.Indicator />
                </Tabs.Tab>
              </Tabs.List>
            </Tabs.ListContainer>
            <Tabs.Panel className="p-4" id="execution">
              <VerbosePanel
                onClear={() => {
                  if (!activeSessionId) {
                    return;
                  }
                  setVerboseRunsBySession((current) => ({
                    ...current,
                    [activeSessionId]: [],
                  }));
                }}
                runs={activeSessionId ? verboseRunsBySession[activeSessionId] ?? [] : []}
              />
            </Tabs.Panel>
            <Tabs.Panel className="p-4" id="memory">
              <Card className="min-h-56 border border-line bg-canvas" variant="transparent">
                <Card.Header>
                  <Card.Title className="flex items-center gap-2 text-sm">
                    <Bot aria-hidden="true" className="size-4 text-brand" />
                    Resumen conversacional
                  </Card.Title>
                </Card.Header>
                <Card.Content>
                  {detail?.memory_summary ? (
                    <p className="whitespace-pre-wrap text-sm leading-6 text-content-secondary">
                      {detail.memory_summary}
                    </p>
                  ) : (
                    <div className="py-10 text-center text-sm text-content-secondary">
                      La memoria aparecerá aquí después de la primera respuesta.
                    </div>
                  )}
                </Card.Content>
              </Card>
            </Tabs.Panel>
          </Tabs>
        </aside>
      </div>
      <Separator className="hidden" />
    </section>
  );
}
