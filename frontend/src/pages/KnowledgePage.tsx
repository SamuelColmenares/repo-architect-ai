/**
 * Implements document upload, indexing feedback, metrics, and the knowledge catalog.
 */

import { Alert, Button, Card, Chip, Skeleton, Spinner, Table } from "@heroui/react";
import {
  BookOpenText,
  FileText,
  Files,
  HardDrive,
  Layers3,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";

import { ApiError, getKnowledgeDocuments, uploadKnowledgeDocument } from "../services/api";
import type { KnowledgeDocument, KnowledgeDocumentsResponse } from "../types/api";

const EMPTY_DOCUMENTS: KnowledgeDocumentsResponse = {
  documents: [],
  total_documents: 0,
  total_chunks: 0,
  total_pages: 0,
};

function formatNumber(value: number): string {
  return new Intl.NumberFormat("es").format(value);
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

function statusColor(status: string): "success" | "warning" | "danger" | "default" {
  if (status === "indexed") {
    return "success";
  }
  if (status === "processing") {
    return "warning";
  }
  if (status === "error") {
    return "danger";
  }
  return "default";
}

function documentStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    indexed: "Indexado",
    processing: "Procesando",
    error: "Error",
  };
  return labels[status] ?? status;
}

/**
 * Renders the full knowledge ingestion and technical catalog workflow.
 */
export function KnowledgePage(): React.ReactNode {
  const [data, setData] = useState<KnowledgeDocumentsResponse>(EMPTY_DOCUMENTS);
  const [isLoading, setIsLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadDocuments = useCallback(async () => {
    setIsLoading(true);
    try {
      setData(await getKnowledgeDocuments());
      setError(null);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "No fue posible consultar la base de conocimiento.",
      );
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  const uploadFile = async (file: File | undefined) => {
    if (!file) {
      return;
    }
    const extension = file.name.split(".").at(-1)?.toLowerCase();
    if (extension !== "pdf" && extension !== "md") {
      setError("Solo se admiten archivos con extensión .pdf o .md.");
      return;
    }
    setIsUploading(true);
    setError(null);
    setSuccess(null);
    try {
      const response = await uploadKnowledgeDocument(file);
      setSuccess(
        `${response.document.filename} quedó indexado con ${formatNumber(
          response.document.chunks_count,
        )} particiones.`,
      );
      await loadDocuments();
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 409) {
        setError("El sistema bloqueó el archivo: su contenido SHA-256 ya está registrado.");
      } else {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible indexar el documento.",
        );
      }
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    void uploadFile(event.dataTransfer.files[0]);
  };

  const totalCharacters = data.documents.reduce(
    (total, document) => total + document.total_chars,
    0,
  );
  const metrics = [
    {
      label: "Documentos",
      value: data.total_documents,
      icon: Files,
      detail: "Fuentes registradas",
    },
    {
      label: "Particiones",
      value: data.total_chunks,
      icon: Layers3,
      detail: "Chunks vectorizados",
    },
    {
      label: "Páginas",
      value: data.total_pages,
      icon: FileText,
      detail: "Contenido procesado",
    },
    {
      label: "Caracteres",
      value: totalCharacters,
      icon: HardDrive,
      detail: "Volumen indexado",
    },
  ] as const;

  return (
    <section className="animate-enter-soft space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <span className="font-mono text-xs font-medium uppercase text-brand">RAG local</span>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
            Base de conocimiento
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-content-secondary">
            Indexa fuentes técnicas para que el recuperador cite evidencia trazable durante el flujo.
          </p>
        </div>
        <Chip color="success" variant="soft">
          <ShieldCheck aria-hidden="true" className="size-3.5" />
          SHA-256 activo
        </Chip>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map(({ label, value, icon: Icon, detail }) => (
          <Card key={label} className="border border-line bg-panel">
            <Card.Content className="flex items-center justify-between gap-4">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-content-secondary">
                  {label}
                </p>
                {isLoading ? (
                  <Skeleton className="mt-3 h-8 w-20 rounded-md" />
                ) : (
                  <p className="mt-2 font-mono text-2xl font-semibold">{formatNumber(value)}</p>
                )}
                <p className="mt-1 text-xs text-content-secondary">{detail}</p>
              </div>
              <div className="flex size-10 items-center justify-center rounded-md bg-brand-soft text-brand">
                <Icon aria-hidden="true" className="size-5" />
              </div>
            </Card.Content>
          </Card>
        ))}
      </div>

      {error && (
        <Alert role="alert" status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>Documento no indexado</Alert.Title>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}
      {success && (
        <Alert role="status" status="success">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>Indexación completada</Alert.Title>
            <Alert.Description>{success}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}

      <Card className="border border-line bg-panel">
        <Card.Header>
          <Card.Title>Agregar una fuente</Card.Title>
          <Card.Description>
            Arrastra un archivo o selecciónalo desde el explorador.
          </Card.Description>
        </Card.Header>
        <Card.Content>
          <div
            className={`transition-interactive flex min-h-52 flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center ${
              isDragging
                ? "border-brand bg-brand-soft"
                : "border-line bg-canvas hover:border-brand"
            }`}
            onDragEnter={(event) => {
              event.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={(event) => {
              event.preventDefault();
              if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                setIsDragging(false);
              }
            }}
            onDragOver={(event) => event.preventDefault()}
            onDrop={handleDrop}
          >
            <div className="flex size-12 items-center justify-center rounded-lg bg-panel-elevated text-brand">
              {isUploading ? <Spinner /> : <UploadCloud aria-hidden="true" className="size-6" />}
            </div>
            <p className="mt-4 text-sm font-semibold">
              {isUploading ? "Indexando documento…" : "Suelta aquí un PDF o Markdown"}
            </p>
            <p className="mt-1 text-xs text-content-secondary">Extensiones admitidas: .pdf y .md</p>
            <input
              ref={fileInputRef}
              accept=".pdf,.md,application/pdf,text/markdown"
              className="sr-only"
              id="knowledge-upload"
              onChange={(event) => void uploadFile(event.target.files?.[0])}
              type="file"
            />
            <Button
              className="mt-4"
              isDisabled={isUploading}
              onPress={() => fileInputRef.current?.click()}
              size="sm"
              variant="secondary"
            >
              Seleccionar archivo
            </Button>
          </div>
          <Alert className="mt-4" status="accent">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>Requisito técnico</Alert.Title>
              <Alert.Description>
                Solo se admiten PDFs con texto digital; los documentos escaneados únicamente como
                imagen no contienen una capa de texto útil. Los duplicados se bloquean mediante
                SHA-256.
              </Alert.Description>
            </Alert.Content>
          </Alert>
        </Card.Content>
      </Card>

      <Card className="border border-line bg-panel">
        <Card.Header>
          <div className="flex w-full items-center justify-between gap-4">
            <div>
              <Card.Title>Catálogo técnico</Card.Title>
              <Card.Description>Documentos disponibles para recuperación semántica.</Card.Description>
            </div>
            <BookOpenText aria-hidden="true" className="size-5 text-brand" />
          </div>
        </Card.Header>
        <Card.Content className="px-0 pb-0">
          <Table variant="secondary">
            <Table.ScrollContainer>
              <Table.Content aria-label="Documentos de conocimiento" className="min-w-[980px]">
                <Table.Header>
                  <Table.Column isRowHeader>Nombre</Table.Column>
                  <Table.Column>Tipo</Table.Column>
                  <Table.Column>Páginas</Table.Column>
                  <Table.Column>Chunks</Table.Column>
                  <Table.Column>Caracteres</Table.Column>
                  <Table.Column>Estado</Table.Column>
                  <Table.Column>Fecha de carga</Table.Column>
                </Table.Header>
                <Table.Body
                  renderEmptyState={() => (
                    <div className="py-12 text-center text-sm text-content-secondary">
                      Aún no hay documentos indexados.
                    </div>
                  )}
                >
                  {data.documents.map((document: KnowledgeDocument) => (
                    <Table.Row key={document.id}>
                      <Table.Cell>
                        <span className="max-w-64 truncate font-mono text-xs">
                          {document.filename}
                        </span>
                      </Table.Cell>
                      <Table.Cell>
                        <Chip size="sm" variant="soft">
                          {document.file_type}
                        </Chip>
                      </Table.Cell>
                      <Table.Cell>{document.pages ?? "—"}</Table.Cell>
                      <Table.Cell>{formatNumber(document.chunks_count)}</Table.Cell>
                      <Table.Cell>{formatNumber(document.total_chars)}</Table.Cell>
                      <Table.Cell>
                        <Chip color={statusColor(document.status)} size="sm" variant="soft">
                          {documentStatusLabel(document.status)}
                        </Chip>
                      </Table.Cell>
                      <Table.Cell>{formatDate(document.created_at)}</Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Content>
            </Table.ScrollContainer>
          </Table>
        </Card.Content>
      </Card>
    </section>
  );
}
