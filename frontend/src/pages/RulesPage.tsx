/**
 * Implements read-only inspection and copying of architecture rules and metaprompts.
 */

import { Alert, Button, Card, Chip, Skeleton, Spinner, Tabs } from "@heroui/react";
import { Check, Clipboard, Code2, FileCode2, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

import { getRules } from "../services/api";
import type { PromptDocument, RulesResponse } from "../types/api";

function promptId(filename: string): string {
  return filename.replace(".md", "").replaceAll("_", "-");
}

/**
 * Renders the rules and agent metaprompt documentation.
 */
export function RulesPage(): React.ReactNode {
  const [rules, setRules] = useState<RulesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedFile, setCopiedFile] = useState<string | null>(null);

  useEffect(() => {
    void getRules()
      .then(setRules)
      .catch((requestError: unknown) => {
        setError(
          requestError instanceof Error
            ? requestError.message
            : "No fue posible leer las reglas.",
        );
      });
  }, []);

  const copyPrompt = async (document: PromptDocument) => {
    await navigator.clipboard.writeText(document.content);
    setCopiedFile(document.filename);
    window.setTimeout(() => setCopiedFile(null), 1600);
  };

  const renderDocument = (document: PromptDocument) => (
    <Card className="border border-line bg-panel">
      <Card.Header>
        <div className="flex w-full items-start justify-between gap-4">
          <div className="min-w-0">
            <Card.Title>{document.filename}</Card.Title>
            <Card.Description>Contenido vigente leído directamente desde backend/prompts.</Card.Description>
          </div>
          <Button
            aria-label={`Copiar ${document.filename}`}
            isDisabled={copiedFile === document.filename}
            isIconOnly
            onPress={() => void copyPrompt(document)}
            size="sm"
            variant="tertiary"
          >
            {copiedFile === document.filename ? (
              <Check aria-hidden="true" className="size-4 text-status-success" />
            ) : (
              <Clipboard aria-hidden="true" className="size-4" />
            )}
          </Button>
        </div>
      </Card.Header>
      <Card.Content>
        <pre className="max-h-[58vh] overflow-auto whitespace-pre-wrap rounded-md border border-line bg-canvas p-5 font-mono text-xs leading-6 text-content-secondary sm:text-sm">
          {document.content}
        </pre>
      </Card.Content>
    </Card>
  );

  return (
    <section className="animate-enter-soft space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <span className="font-mono text-xs font-medium uppercase text-brand">Gobernanza</span>
          <h2 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
            Reglas de arquitectura
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-content-secondary">
            Contrato de lectura para restricciones obligatorias, opcionales y metaprompts.
          </p>
        </div>
        <Chip color="success" variant="soft">
          <ShieldCheck aria-hidden="true" className="size-3.5" />
          Solo lectura
        </Chip>
      </div>

      {error && (
        <Alert role="alert" status="danger">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>No fue posible consultar las reglas</Alert.Title>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert>
      )}

      {!rules && !error ? (
        <Card className="border border-line bg-panel">
          <Card.Content className="space-y-4 py-10">
            <div className="flex items-center gap-2 text-sm text-content-secondary">
              <Spinner size="sm" />
              Cargando configuración vigente
            </div>
            <Skeleton className="h-5 w-1/3 rounded-md" />
            <Skeleton className="h-64 w-full rounded-md" />
          </Card.Content>
        </Card>
      ) : rules ? (
        <Tabs className="w-full" variant="secondary">
          <Tabs.ListContainer>
            <Tabs.List aria-label="Categorías de reglas" className="w-full overflow-x-auto">
              <Tabs.Tab id="mandatory">
                <FileCode2 aria-hidden="true" className="size-4" />
                obligatorias.md
                <Tabs.Indicator />
              </Tabs.Tab>
              <Tabs.Tab id="optional">
                <FileCode2 aria-hidden="true" className="size-4" />
                opcionales.md
                <Tabs.Indicator />
              </Tabs.Tab>
              <Tabs.Tab id="metaprompts">
                <Code2 aria-hidden="true" className="size-4" />
                Metaprompts 01–04
                <Tabs.Indicator />
              </Tabs.Tab>
            </Tabs.List>
          </Tabs.ListContainer>
          <Tabs.Panel className="pt-5" id="mandatory">
            {renderDocument(rules.obligatorias)}
          </Tabs.Panel>
          <Tabs.Panel className="pt-5" id="optional">
            {renderDocument(rules.opcionales)}
          </Tabs.Panel>
          <Tabs.Panel className="pt-5" id="metaprompts">
            <Tabs className="w-full">
              <Tabs.ListContainer>
                <Tabs.List aria-label="Metaprompts de agentes" className="w-full overflow-x-auto">
                  {rules.metaprompts.map((document) => (
                    <Tabs.Tab key={document.filename} id={promptId(document.filename)}>
                      <span className="font-mono text-xs">{document.filename.slice(0, 2)}</span>
                      <Tabs.Indicator />
                    </Tabs.Tab>
                  ))}
                </Tabs.List>
              </Tabs.ListContainer>
              {rules.metaprompts.map((document) => (
                <Tabs.Panel className="pt-5" id={promptId(document.filename)} key={document.filename}>
                  {renderDocument(document)}
                </Tabs.Panel>
              ))}
            </Tabs>
          </Tabs.Panel>
        </Tabs>
      ) : null}
    </section>
  );
}
