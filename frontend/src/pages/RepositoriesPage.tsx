/**
 * Implements the generated repository history catalog.
 */

import { Button, Card, Chip, Skeleton, Table } from "@heroui/react";
import { Boxes, ExternalLink, Github, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { getRepositories } from "../services/api";
import type { GeneratedRepository } from "../types/api";

function parseStringArray(value: string): string[] {
  try {
    const parsed = JSON.parse(value) as unknown;
    return Array.isArray(parsed) ? parsed.map(String) : [];
  } catch {
    return [];
  }
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("es", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function repositoryStatusColor(status: string): "success" | "warning" | "danger" | "default" {
  if (status === "published" || status === "completed" || status === "generated") {
    return "success";
  }
  if (status === "local_only" || status === "pending" || status === "processing") {
    return "warning";
  }
  if (status === "github_error" || status === "error" || status === "failed") {
    return "danger";
  }
  return "default";
}

/**
 * Renders generated repositories and an onboarding state for the first proposal.
 */
export function RepositoriesPage(): React.ReactNode {
  const [repositories, setRepositories] = useState<GeneratedRepository[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    void getRepositories()
      .then(setRepositories)
      .catch((requestError: unknown) => {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible consultar el historial.",
        );
        setRepositories([]);
      });
  }, []);

  return (
    <section className="animate-enter-soft space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <span className="font-mono text-xs font-medium uppercase text-brand">Catálogo</span>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
            Repositorios generados
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-content-secondary">
            Historial de scaffolding materializado localmente y publicado en GitHub.
          </p>
        </div>
        <Button onPress={() => navigate("/")} variant="primary">
          <Plus aria-hidden="true" className="size-4" />
          Crear propuesta
        </Button>
      </div>

      {error && (
        <Card className="border border-status-error bg-panel" role="alert">
          <Card.Content className="text-sm text-status-error">{error}</Card.Content>
        </Card>
      )}

      {repositories === null ? (
        <Card className="border border-line bg-panel">
          <Card.Content className="space-y-4">
            <Skeleton className="h-10 w-full rounded-md" />
            <Skeleton className="h-10 w-full rounded-md" />
            <Skeleton className="h-10 w-full rounded-md" />
          </Card.Content>
        </Card>
      ) : repositories.length === 0 ? (
        <Card className="border border-line bg-panel">
          <Card.Content className="flex min-h-96 flex-col items-center justify-center text-center">
            <div className="flex size-14 items-center justify-center rounded-lg bg-brand-soft text-brand">
              <Boxes aria-hidden="true" className="size-7" />
            </div>
            <h3 className="mt-5 text-lg font-semibold">Tu catálogo está listo</h3>
            <p className="mt-2 max-w-md text-sm leading-6 text-content-secondary">
              Aún no existen repositorios registrados. Crea una propuesta desde el Chat
              Multiagente y aquí aparecerá el historial de generación.
            </p>
            <Button className="mt-5" onPress={() => navigate("/")} variant="primary">
              Ir al chat multiagente
            </Button>
          </Card.Content>
        </Card>
      ) : (
        <Card className="border border-line bg-panel">
          <Card.Header>
            <div className="flex w-full items-center justify-between gap-3">
              <div>
                <Card.Title>Historial técnico</Card.Title>
                <Card.Description>{repositories.length} repositorios registrados.</Card.Description>
              </div>
              <Boxes aria-hidden="true" className="size-5 text-brand" />
            </div>
          </Card.Header>
          <Card.Content className="px-0 pb-0">
            <Table variant="secondary">
              <Table.ScrollContainer>
                <Table.Content aria-label="Repositorios generados" className="min-w-[1180px]">
                  <Table.Header>
                    <Table.Column isRowHeader>Repositorio</Table.Column>
                    <Table.Column>Topología</Table.Column>
                    <Table.Column>Tecnologías</Table.Column>
                    <Table.Column>Opcionales excluidos</Table.Column>
                    <Table.Column>Ruta local</Table.Column>
                    <Table.Column>GitHub</Table.Column>
                    <Table.Column>Estado</Table.Column>
                    <Table.Column>Fecha</Table.Column>
                  </Table.Header>
                  <Table.Body>
                    {repositories.map((repository) => {
                      const technologies = parseStringArray(repository.technologies_json);
                      const excluded = parseStringArray(repository.excluded_optionals_json);
                      return (
                        <Table.Row key={repository.id}>
                          <Table.Cell>
                            <span className="font-mono text-xs font-semibold">
                              {repository.repo_name}
                            </span>
                          </Table.Cell>
                          <Table.Cell>
                            <Chip size="sm" variant="soft">
                              {repository.topology}
                            </Chip>
                          </Table.Cell>
                          <Table.Cell>
                            <div className="flex max-w-64 flex-wrap gap-1">
                              {technologies.map((technology) => (
                                <Chip key={technology} size="sm" variant="soft">
                                  {technology}
                                </Chip>
                              ))}
                            </div>
                          </Table.Cell>
                          <Table.Cell>
                            <span className="text-xs text-content-secondary">
                              {excluded.join(", ") || "Ninguno"}
                            </span>
                          </Table.Cell>
                          <Table.Cell>
                            <span className="block max-w-52 truncate font-mono text-xs">
                              {repository.local_path}
                            </span>
                          </Table.Cell>
                          <Table.Cell>
                            {repository.github_url ? (
                              <a
                                className="inline-flex items-center gap-1 text-sm text-brand hover:underline"
                                href={repository.github_url}
                                rel="noreferrer"
                                target="_blank"
                              >
                                <Github aria-hidden="true" className="size-4" />
                                Abrir
                                <ExternalLink aria-hidden="true" className="size-3" />
                              </a>
                            ) : (
                              <span className="text-xs text-content-secondary">Local</span>
                            )}
                          </Table.Cell>
                          <Table.Cell>
                            <Chip
                              color={repositoryStatusColor(repository.status)}
                              size="sm"
                              variant="soft"
                            >
                              {repository.status === "github_error"
                                ? "github_error"
                                : repository.status}
                            </Chip>
                          </Table.Cell>
                          <Table.Cell>{formatDate(repository.created_at)}</Table.Cell>
                        </Table.Row>
                      );
                    })}
                  </Table.Body>
                </Table.Content>
              </Table.ScrollContainer>
            </Table>
          </Card.Content>
        </Card>
      )}
    </section>
  );
}
