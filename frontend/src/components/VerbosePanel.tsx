/**
 * Renders browser-memory verbose telemetry grouped by user interaction.
 */

import {
  Accordion,
  Button,
  Card,
  Chip,
  Disclosure,
  ScrollShadow,
} from "@heroui/react";
import {
  Bot,
  Check,
  ChevronDown,
  Clipboard,
  Clock3,
  Database,
  RotateCcw,
} from "lucide-react";
import { useState } from "react";

import type {
  VerboseAgentRun,
  VerboseInteractionRun,
} from "../types/api";

/** Props accepted by the verbose observability panel. */
export interface VerbosePanelProps {
  runs: VerboseInteractionRun[];
  onClear: () => void;
}

function formatTime(value: string): string {
  return new Intl.DateTimeFormat("es", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date(value));
}

function statusLabel(status: VerboseInteractionRun["status"]): string {
  if (status === "running") {
    return "En ejecución";
  }
  if (status === "error") {
    return "Error";
  }
  return "Completado";
}

function statusColor(
  status: VerboseInteractionRun["status"],
): "accent" | "success" | "danger" {
  if (status === "running") {
    return "accent";
  }
  if (status === "error") {
    return "danger";
  }
  return "success";
}

function renderValue(value: unknown): React.ReactNode {
  if (value === undefined || value === null || value === "") {
    return <span className="text-content-secondary">Sin datos</span>;
  }
  if (typeof value === "string" || typeof value === "number") {
    return <span className="break-words">{String(value)}</span>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="text-content-secondary">Sin elementos</span>;
    }
    return (
      <div className="flex flex-wrap gap-2">
        {value.map((item, index) => (
          <Chip key={`${String(item)}-${index}`} size="sm" variant="soft">
            {typeof item === "string" ? item : JSON.stringify(item)}
          </Chip>
        ))}
      </div>
    );
  }
  return (
    <pre className="max-h-48 overflow-auto whitespace-pre-wrap font-mono text-xs leading-5 text-content-secondary">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

function AgentDetails({ agent }: { agent: VerboseAgentRun }): React.ReactNode {
  const [copied, setCopied] = useState(false);
  const analysis =
    agent.analisis && typeof agent.analisis === "object"
      ? agent.analisis
      : null;
  const copyJson = async () => {
    await navigator.clipboard.writeText(
      JSON.stringify(agent.respuesta_modelo, null, 2),
    );
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="space-y-4">
      <section className="space-y-2">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-content-secondary">
          Qué procesó
        </h4>
        <div className="rounded-md bg-canvas p-3 text-sm leading-6 text-content">
          {renderValue(agent.proceso)}
        </div>
      </section>

      <section className="space-y-2">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-content-secondary">
          Análisis y decisiones
        </h4>
        <div className="rounded-md border border-line bg-canvas p-3 text-sm">
          {analysis ? (
            <dl className="space-y-3">
              {Object.entries(analysis).map(([key, value]) => (
                <div key={key}>
                  <dt className="font-mono text-xs text-content-secondary">{key}</dt>
                  <dd className="mt-1">{renderValue(value)}</dd>
                </div>
              ))}
            </dl>
          ) : (
            renderValue(agent.analisis)
          )}
        </div>
      </section>

      <Disclosure>
        <Disclosure.Heading>
          <Disclosure.Trigger className="flex w-full items-center justify-between rounded-md bg-canvas px-3 py-2 text-left text-xs font-medium">
            Respuesta del modelo (JSON)
            <Disclosure.Indicator />
          </Disclosure.Trigger>
        </Disclosure.Heading>
        <Disclosure.Content>
          <Disclosure.Body className="mt-2 rounded-md border border-line bg-canvas">
            <div className="flex justify-end border-b border-line p-2">
              <Button
                aria-label="Copiar respuesta JSON del modelo"
                isIconOnly
                onPress={() => void copyJson()}
                size="sm"
                variant="tertiary"
              >
                {copied ? (
                  <Check aria-hidden="true" className="size-3.5 text-status-success" />
                ) : (
                  <Clipboard aria-hidden="true" className="size-3.5" />
                )}
              </Button>
            </div>
            <ScrollShadow className="max-h-72" orientation="vertical">
              <pre className="min-w-max overflow-x-auto whitespace-pre p-3 font-mono text-xs leading-5 text-content-secondary">
                {JSON.stringify(agent.respuesta_modelo, null, 2)}
              </pre>
            </ScrollShadow>
          </Disclosure.Body>
        </Disclosure.Content>
      </Disclosure>
    </div>
  );
}

/**
 * Displays all in-memory interaction runs for the active chat session.
 */
export function VerbosePanel({
  runs,
  onClear,
}: VerbosePanelProps): React.ReactNode {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <p className="min-w-0 font-mono text-xs text-content-secondary">
          VERBOSE · HISTORIAL EN MEMORIA
        </p>
        <Button
          className="shrink-0 whitespace-nowrap"
          isDisabled={runs.length === 0}
          onPress={onClear}
          size="sm"
          variant="tertiary"
        >
          <RotateCcw aria-hidden="true" className="size-3.5" />
          Limpiar traza visual
        </Button>
      </div>

      {runs.length === 0 ? (
        <Card className="border border-line bg-canvas" variant="transparent">
          <Card.Content className="py-12 text-center">
            <Bot aria-hidden="true" className="mx-auto size-6 text-content-secondary" />
            <p className="mt-3 text-sm text-content-secondary">
              La traza aparecerá al enviar un mensaje. Solo se conserva en memoria.
            </p>
          </Card.Content>
        </Card>
      ) : (
        <Accordion className="space-y-3">
          {runs.map((run, index) => (
            <Accordion.Item
              className="rounded-md border border-line bg-canvas"
              id={run.runId}
              key={run.runId}
              defaultExpanded={index === 0}
            >
              <Accordion.Heading>
                <Accordion.Trigger className="px-3 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className="font-mono text-xs text-brand">
                        Interacción #{run.runNumber}
                      </span>
                      <Chip
                        className="shrink-0 whitespace-nowrap"
                        color={statusColor(run.status)}
                        size="sm"
                        variant="soft"
                      >
                        {run.status === "running" && (
                          <span
                            aria-hidden="true"
                            className="size-2 animate-agent-pulse rounded-full bg-brand"
                          />
                        )}
                        <Chip.Label>{statusLabel(run.status)}</Chip.Label>
                      </Chip>
                    </span>
                    <span className="mt-1 block truncate text-xs text-content-secondary">
                      {formatTime(run.timestamp)} · {run.userMessage}
                    </span>
                  </span>
                  <Accordion.Indicator>
                    <ChevronDown className="size-4" />
                  </Accordion.Indicator>
                </Accordion.Trigger>
              </Accordion.Heading>
              <Accordion.Panel>
                <Accordion.Body className="space-y-3 border-t border-line p-3">
                  {run.errorMessage && (
                    <p className="rounded-md border border-status-error bg-brand-soft p-3 text-sm text-status-error">
                      {run.errorMessage}
                    </p>
                  )}
                  {run.agents.map((agent) => (
                    <Card
                      className="border border-line bg-panel"
                      key={agent.key}
                      variant="transparent"
                    >
                      <Disclosure>
                        <Disclosure.Heading>
                          <Disclosure.Trigger className="flex w-full items-center justify-between gap-2 px-3 py-3 text-left">
                            <span className="flex min-w-0 items-center gap-2">
                              <span
                                className={`size-2 shrink-0 rounded-full ${
                                  agent.status === "running"
                                    ? "animate-agent-pulse bg-brand"
                                    : "bg-status-success"
                                }`}
                              />
                              <span className="text-sm font-medium capitalize">
                                {agent.step}
                              </span>
                              <span className="font-mono text-xs text-content-secondary">
                                iteración {agent.iteration || 1}
                              </span>
                            </span>
                            <span className="flex shrink-0 items-center gap-1 font-mono text-xs text-content-secondary">
                              <Clock3 aria-hidden="true" className="size-3.5" />
                              {agent.duration_ms === undefined
                                ? "procesando"
                                : `${agent.duration_ms} ms`}
                            </span>
                            <Disclosure.Indicator />
                          </Disclosure.Trigger>
                        </Disclosure.Heading>
                        <Disclosure.Content>
                          <Disclosure.Body className="border-t border-line p-3">
                            <AgentDetails agent={agent} />
                          </Disclosure.Body>
                        </Disclosure.Content>
                      </Disclosure>
                    </Card>
                  ))}

                  {run.ragResult && (
                    <Card className="border border-line bg-panel" variant="transparent">
                      <Card.Header>
                        <div className="flex w-full items-center justify-between gap-2">
                          <Card.Title className="flex items-center gap-2 text-sm">
                            <Database aria-hidden="true" className="size-4 text-brand" />
                            Resultado RAG
                          </Card.Title>
                          <Chip
                            color={
                              run.ragResult.origen === "rag" ? "success" : "warning"
                            }
                            size="sm"
                            variant="soft"
                          >
                            {run.ragResult.origen === "rag"
                              ? "RAG"
                              : "Respaldo LLM"}
                          </Chip>
                        </div>
                      </Card.Header>
                      <Card.Content className="space-y-4">
                        <div>
                          <p className="text-xs text-content-secondary">Consulta</p>
                          <p className="mt-1 font-mono text-xs text-content">
                            {run.ragResult.consulta_rag_en}
                          </p>
                        </div>
                        <div>
                          <p className="text-xs text-content-secondary">
                            Embedding · {run.ragResult.embedding_info.dimension} dimensiones
                          </p>
                          <pre className="mt-1 overflow-x-auto rounded-md bg-canvas p-2 font-mono text-xs text-content-secondary">
                            [{run.ragResult.embedding_info.muestra
                              .map((value) => value.toFixed(4))
                              .join(", ")}]
                          </pre>
                        </div>
                        <p className="text-sm leading-6 text-content-secondary">
                          {run.ragResult.resumen_evidencia}
                        </p>
                        <Accordion>
                          {run.ragResult.chunks_recuperados.map((chunk) => (
                            <Accordion.Item
                              id={`${run.runId}-${chunk.chunk_id}`}
                              key={`${run.runId}-${chunk.chunk_id}`}
                            >
                              <Accordion.Heading>
                                <Accordion.Trigger>
                                  <span className="min-w-0 flex-1 truncate font-mono text-xs">
                                    {chunk.source_file} · p.{chunk.page}
                                  </span>
                                  <span className="ms-2 font-mono text-xs text-brand">
                                    {chunk.similarity.toFixed(3)}
                                  </span>
                                  <Accordion.Indicator>
                                    <ChevronDown className="size-4" />
                                  </Accordion.Indicator>
                                </Accordion.Trigger>
                              </Accordion.Heading>
                              <Accordion.Panel>
                                <Accordion.Body>
                                  <pre className="max-h-64 overflow-auto whitespace-pre-wrap font-mono text-xs leading-5 text-content-secondary">
                                    {chunk.text}
                                  </pre>
                                </Accordion.Body>
                              </Accordion.Panel>
                            </Accordion.Item>
                          ))}
                        </Accordion>
                      </Card.Content>
                    </Card>
                  )}
                </Accordion.Body>
              </Accordion.Panel>
            </Accordion.Item>
          ))}
        </Accordion>
      )}
    </div>
  );
}
