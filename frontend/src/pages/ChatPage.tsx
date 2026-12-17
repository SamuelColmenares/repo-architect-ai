/**
 * Implements the multi-agent architecture chat, proposal editor, and live observability.
 */

import {
  Accordion,
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  CheckboxGroup,
  Chip,
  Disclosure,
  Label,
  Modal,
  ScrollShadow,
  Separator,
  Spinner,
  Tabs,
  TextArea,
  Tooltip,
} from "@heroui/react";
import {
  Bot,
  Box,
  Check,
  ChevronDown,
  Clock3,
  Database,
  FileJson,
  FolderTree,
  GitBranch,
  MessageSquarePlus,
  Send,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import {
  createChat,
  getChatDetail,
  getChats,
  streamChatMessage,
  updateProposalOptionals,
} from "../services/api";
import type {
  AgentStep,
  AgentStreamEvent,
  AgentTrace,
  ArchitectureProposal,
  ChatDetailResponse,
  ChatMessage,
  ChatSession,
  OptionalCapability,
  ProposalEvaluation,
  RetrievalChunk,
  RetrievalResult,
  StreamEvent,
} from "../types/api";

const OPTIONALS: readonly { value: OptionalCapability; label: string }[] = [
  { value: "docker", label: "Docker" },
  { value: "ci_cd", label: "CI/CD" },
  { value: "linter_formatter", label: "Linter y formatter" },
  { value: "testing", label: "Testing" },
  { value: "openapi", label: "OpenAPI" },
] as const;

const AGENTS: readonly { step: AgentStep; label: string }[] = [
  { step: "analizador", label: "Analizador" },
  { step: "recuperador", label: "Recuperador" },
  { step: "generador", label: "Generador" },
  { step: "evaluador", label: "Evaluador" },
] as const;

interface LiveExecution {
  key: string;
  step: AgentStep;
  iteration: number;
  status: AgentStreamEvent["status"];
  payload: Record<string, unknown>;
  startedAt: number;
  durationMs?: number;
}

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
      value.topologia !== "" &&
      typeof value.justificacion_topologia === "string" &&
      typeof value.nombre_repositorio === "string" &&
      Array.isArray(value.tecnologias) &&
      Array.isArray(value.opcionales_incluidas) &&
      Array.isArray(value.arbol_archivos) &&
      isRecord(value.metadatos_service_catalog),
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

function asRetrievalResult(value: unknown): RetrievalResult | null {
  if (!isRecord(value)) {
    return null;
  }
  const candidate =
    isRecord(value.retrieval) && "source_type" in value.retrieval
      ? value.retrieval
      : value;
  if (
    typeof candidate.source_type !== "string" ||
    !Array.isArray(candidate.embedding_sample) ||
    !Array.isArray(candidate.chunks)
  ) {
    return null;
  }
  return candidate as unknown as RetrievalResult;
}

function evaluationsFromExecutions(
  executions: LiveExecution[],
  traces: AgentTrace[],
): Array<{ iteration: number; evaluation: ProposalEvaluation }> {
  const values = executions
    .filter((entry) => entry.step === "evaluador" && entry.status === "completed")
    .map((entry) => ({ iteration: entry.iteration, payload: entry.payload }));
  for (const trace of traces) {
    if (trace.agent_name === "evaluador") {
      values.push({ iteration: trace.iteration, payload: trace.payload });
    }
  }
  return values
    .filter(
      (value): value is { iteration: number; payload: Record<string, unknown> } =>
        typeof value.payload.aprobado === "boolean" &&
        typeof value.payload.puntaje === "number" &&
        Array.isArray(value.payload.observaciones) &&
        Array.isArray(value.payload.correcciones),
    )
    .filter(
      (value, index, collection) =>
        collection.findIndex(
          (candidate) =>
            candidate.iteration === value.iteration &&
            candidate.payload.puntaje === value.payload.puntaje,
        ) === index,
    )
    .map((value) => ({
      iteration: value.iteration,
      evaluation: value.payload as unknown as ProposalEvaluation,
    }))
    .sort((left, right) => left.iteration - right.iteration);
}

function tracesToExecutions(traces: AgentTrace[]): LiveExecution[] {
  return traces.map((trace) => ({
    key: `trace-${trace.id}`,
    step: trace.agent_name,
    iteration: trace.iteration,
    status: "completed",
    payload: trace.payload,
    startedAt: 0,
    durationMs: trace.duration_ms,
  }));
}

function retrievalFromState(
  executions: LiveExecution[],
  traces: AgentTrace[],
): RetrievalResult | null {
  for (let index = executions.length - 1; index >= 0; index -= 1) {
    const retrieval = asRetrievalResult(executions[index].payload);
    if (retrieval) {
      return retrieval;
    }
  }
  for (let index = traces.length - 1; index >= 0; index -= 1) {
    const retrieval = asRetrievalResult(traces[index].payload);
    if (retrieval) {
      return retrieval;
    }
  }
  return null;
}

/**
 * Renders the full multi-agent chat workflow and architecture proposal.
 */
export function ChatPage(): React.ReactNode {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ChatDetailResponse | null>(null);
  const [message, setMessage] = useState("");
  const [executions, setExecutions] = useState<LiveExecution[]>([]);
  const [isBusy, setIsBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [optionalsSaving, setOptionalsSaving] = useState(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const proposal = detail?.last_proposal_json ?? null;
  const structuredProposal = isStructuredProposal(proposal) ? proposal : null;
  const retrieval = useMemo(
    () => retrievalFromState(executions, detail?.agent_traces ?? []),
    [executions, detail?.agent_traces],
  );
  const evaluations = useMemo(
    () => evaluationsFromExecutions(executions, detail?.agent_traces ?? []),
    [executions, detail?.agent_traces],
  );

  const loadSession = useCallback(async (sessionId: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await getChatDetail(sessionId);
      setActiveSessionId(sessionId);
      setDetail(response);
      setExecutions(tracesToExecutions(response.agent_traces));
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
  }, [detail?.messages.length, executions.length]);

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
      setExecutions([]);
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
      return;
    }
    if (event.event === "done") {
      setDetail((current) =>
        current
          ? {
              ...current,
              memory_summary: event.memory_summary,
              last_proposal_json: event.proposal,
              messages: current.messages.some(
                (item) =>
                  item.role === "assistant" &&
                  displayMessage(item) === event.proposal.respuesta_usuario,
              )
                ? current.messages
                : [
                    ...current.messages,
                    {
                      id: Date.now(),
                      session_id: current.session.id,
                      role: "assistant",
                      content: JSON.stringify(event.proposal),
                      created_at: new Date().toISOString(),
                    },
                  ],
            }
          : current,
      );
      setIsBusy(false);
      void getChats().then(setSessions).catch(() => undefined);
      return;
    }
    const key = `${event.step}-${event.iteration}`;
    setExecutions((current) => {
      const existing = current.find((entry) => entry.key === key);
      if (event.status === "started") {
        if (existing) {
          return current;
        }
        return [
          ...current,
          {
            key,
            step: event.step,
            iteration: event.iteration,
            status: event.status,
            payload: event.payload,
            startedAt: Date.now(),
          },
        ];
      }
      if (!existing) {
        return [
          ...current,
          {
            key,
            step: event.step,
            iteration: event.iteration,
            status: event.status,
            payload: event.payload,
            startedAt: Date.now(),
          },
        ];
      }
      return current.map((entry) =>
        entry.key === key
          ? {
              ...entry,
              status: event.status,
              payload: event.payload,
              durationMs:
                event.status === "completed"
                  ? Math.max(1, Date.now() - entry.startedAt)
                  : entry.durationMs,
            }
          : entry,
      );
    });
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
    setExecutions([]);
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
    } catch (requestError) {
      if (!controller.signal.aborted) {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible completar la solicitud.",
        );
      }
      setIsBusy(false);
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
                        Service Catalog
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
                              <p className="text-sm text-content-secondary">
                                Revisa la configuración antes de habilitar el generador.
                              </p>
                              <dl className="grid gap-3 rounded-md bg-panel p-4 text-sm sm:grid-cols-2">
                                <div>
                                  <dt className="text-content-secondary">Repositorio</dt>
                                  <dd className="mt-1 font-mono font-medium">
                                    {structuredProposal.nombre_repositorio}
                                  </dd>
                                </div>
                                <div>
                                  <dt className="text-content-secondary">Topología</dt>
                                  <dd className="mt-1 font-mono font-medium">
                                    {structuredProposal.topologia}
                                  </dd>
                                </div>
                                <div className="sm:col-span-2">
                                  <dt className="text-content-secondary">Tecnologías</dt>
                                  <dd className="mt-1">{structuredProposal.tecnologias.join(", ")}</dd>
                                </div>
                                <div className="sm:col-span-2">
                                  <dt className="text-content-secondary">Opcionales incluidos</dt>
                                  <dd className="mt-1">
                                    {structuredProposal.opcionales_incluidas.join(", ") || "Ninguno"}
                                  </dd>
                                </div>
                              </dl>
                              <Alert status="warning">
                                <Alert.Indicator />
                                <Alert.Content>
                                  <Alert.Title>Próximo hito</Alert.Title>
                                  <Alert.Description>
                                    El generador local y la integración con GitHub se habilitarán en el
                                    Paso 7. Esta confirmación deja el contrato preparado.
                                  </Alert.Description>
                                </Alert.Content>
                              </Alert>
                            </Modal.Body>
                            <Modal.Footer>
                              <Button slot="close" variant="tertiary">
                                Volver
                              </Button>
                              <Button isDisabled>
                                Crear repositorio en Paso 7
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
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="font-mono text-xs text-content-secondary">VERBOSE · 4 AGENTES</p>
                  {isBusy && <Badge color="accent">En ejecución</Badge>}
                </div>

                {AGENTS.map((agent) => {
                  const entries = executions.filter((entry) => entry.step === agent.step);
                  const latest = entries.at(-1);
                  const active =
                    latest !== undefined && latest.status !== "completed";
                  return (
                    <Card
                      key={agent.step}
                      className={`border ${
                        active ? "border-brand bg-brand-soft" : "border-line bg-canvas"
                      }`}
                      variant="transparent"
                    >
                      <Card.Header className="py-3">
                        <div className="flex w-full items-center justify-between gap-2">
                          <Card.Title className="flex items-center gap-2 text-sm">
                            <span
                              className={`size-2 rounded-full ${
                                active
                                  ? "animate-agent-pulse bg-brand"
                                  : latest?.status === "completed"
                                    ? "bg-status-success"
                                    : "bg-content-secondary/40"
                              }`}
                            />
                            {agent.label}
                          </Card.Title>
                          <span className="flex items-center gap-1 font-mono text-xs text-content-secondary">
                            <Clock3 aria-hidden="true" className="size-3.5" />
                            {latest?.durationMs ? `${latest.durationMs} ms` : active ? "procesando" : "—"}
                          </span>
                        </div>
                      </Card.Header>
                      {latest?.status === "completed" && (
                        <Card.Content className="pt-0">
                          <p className="font-mono text-xs text-content-secondary">
                            Iteración {latest.iteration || 1} · completado
                          </p>
                        </Card.Content>
                      )}
                    </Card>
                  );
                })}

                {retrieval && (
                  <Card className="border border-line bg-canvas" variant="transparent">
                    <Card.Header>
                      <div className="flex w-full items-center justify-between">
                        <Card.Title className="flex items-center gap-2 text-sm">
                          <Database aria-hidden="true" className="size-4 text-brand" />
                          Evidencia RAG
                        </Card.Title>
                        <Badge color={retrieval.source_type === "rag" ? "success" : "warning"} variant="soft">
                          {retrieval.source_type === "rag" ? "RAG" : "Respaldo LLM"}
                        </Badge>
                      </div>
                      <Card.Description>
                        Mejor similitud: {retrieval.best_score.toFixed(3)} · umbral{" "}
                        {retrieval.threshold.toFixed(3)}
                      </Card.Description>
                    </Card.Header>
                    <Card.Content className="space-y-4">
                      <div>
                        <p className="font-mono text-xs text-content-secondary">
                          Embedding · {retrieval.embedding_dimension} dimensiones
                        </p>
                        <code className="mt-2 block overflow-x-auto rounded-md bg-panel p-2 text-xs text-content-secondary">
                          [{retrieval.embedding_sample.map((value) => value.toFixed(4)).join(", ")}]
                        </code>
                      </div>
                      <Accordion>
                        {(retrieval.chunks as RetrievalChunk[]).map((chunk) => (
                          <Accordion.Item key={chunk.chunk_id} id={chunk.chunk_id}>
                            <Accordion.Heading>
                              <Accordion.Trigger>
                                <span className="min-w-0 flex-1 truncate font-mono text-xs">
                                  {chunk.filename} · p.{chunk.page}
                                </span>
                                <span className="ms-2 font-mono text-xs text-brand">
                                  {chunk.score.toFixed(3)}
                                </span>
                                <Accordion.Indicator>
                                  <ChevronDown className="size-4" />
                                </Accordion.Indicator>
                              </Accordion.Trigger>
                            </Accordion.Heading>
                            <Accordion.Panel>
                              <Accordion.Body>
                                <pre className="max-h-48 overflow-auto whitespace-pre-wrap font-mono text-xs leading-5 text-content-secondary">
                                  {chunk.text_preview}
                                </pre>
                              </Accordion.Body>
                            </Accordion.Panel>
                          </Accordion.Item>
                        ))}
                      </Accordion>
                    </Card.Content>
                  </Card>
                )}

                {evaluations.length > 0 && (
                  <Card className="border border-line bg-canvas" variant="transparent">
                    <Card.Header>
                      <Card.Title className="flex items-center gap-2 text-sm">
                        <Wrench aria-hidden="true" className="size-4 text-brand" />
                        Rondas del evaluador
                      </Card.Title>
                    </Card.Header>
                    <Card.Content>
                      <Accordion>
                        {evaluations.map(({ iteration, evaluation }) => (
                          <Accordion.Item key={iteration} id={`evaluation-${iteration}`}>
                            <Accordion.Heading>
                              <Accordion.Trigger>
                                Iteración {iteration}
                                <Badge
                                  className="ms-auto"
                                  color={evaluation.aprobado ? "success" : "warning"}
                                  variant="soft"
                                >
                                  {evaluation.puntaje}/10
                                </Badge>
                                <Accordion.Indicator>
                                  <ChevronDown className="size-4" />
                                </Accordion.Indicator>
                              </Accordion.Trigger>
                            </Accordion.Heading>
                            <Accordion.Panel>
                              <Accordion.Body className="space-y-3 text-xs text-content-secondary">
                                <div>
                                  <p className="font-semibold text-content">Observaciones</p>
                                  <ul className="mt-1 list-disc space-y-1 pl-4">
                                    {evaluation.observaciones.map((item) => (
                                      <li key={item}>{item}</li>
                                    ))}
                                  </ul>
                                </div>
                                {evaluation.correcciones.length > 0 && (
                                  <div>
                                    <p className="font-semibold text-content">Correcciones</p>
                                    <ul className="mt-1 list-disc space-y-1 pl-4">
                                      {evaluation.correcciones.map((item) => (
                                        <li key={item}>{item}</li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                              </Accordion.Body>
                            </Accordion.Panel>
                          </Accordion.Item>
                        ))}
                      </Accordion>
                    </Card.Content>
                  </Card>
                )}
              </div>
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
