# Lecciones aprendidas

## Alcance

Este documento resume errores observados durante el desarrollo y las decisiones aplicadas para corregirlos. No sustituye los documentos de arquitectura ni describe funcionalidades no implementadas.

## 1. El prompt podía estar actualizado sin que su resultado llegara al usuario

### Problema

El Agente Analizador generaba un `mensaje_rechazo` descriptivo con las tecnologías permitidas, pero el orquestador lo reemplazaba por una constante genérica:

```text
tecnologias no aprobadas reglas de la compañia
```

La primera hipótesis fue caché. La inspección demostró que el prompt se leía desde disco en cada ejecución.

### Lección

No atribuir a caché un resultado incorrecto antes de rastrear el valor entre productor y consumidor.

### Corrección aplicada

- Conservar `mensaje_rechazo` cuando el analizador lo devuelve.
- Mantener una respuesta determinística de fallback con las tecnologías aprobadas.
- Verificar mediante el stream real, no solo leyendo el prompt.

## 2. La coincidencia exacta de tecnologías producía falsos rechazos

### Problema

El backend comparaba cadenas exactas con `APPROVED_TECHNOLOGIES`. Entradas válidas como `python`, `py` o `phyton` podían diferir de `Python/FastAPI` y ser rechazadas.

### Lección

Los modelos pueden interpretar lenguaje natural, pero las decisiones de política deben normalizarse en código antes de aceptar o rechazar.

### Corrección aplicada

- Alias explícitos para las tecnologías aprobadas.
- Normalización de mayúsculas, minúsculas y tildes.
- Similitud tipográfica controlada.
- Extracción desde el mensaje actual.
- Salida interna canónica, como `Python/FastAPI`.

## 3. Las preguntas Backstage del modelo se duplicaban

### Problema

El analizador podía producir preguntas sobre owner, lifecycle, system o description, mientras Python generaba validaciones equivalentes.

### Lección

Debe existir una sola fuente oficial para los requisitos deterministas.

### Corrección aplicada

- `validate_backstage_requirements()` quedó como fuente oficial.
- Las preguntas del LLM sobre términos Backstage se filtran.
- Las preguntas técnicas restantes se deduplican y se conservan.

## 4. Los datos Backstage no deben inferirse

### Problema

Los valores por defecto silenciosos podían ocultar que owner, system, lifecycle o description faltaban.

### Lección

Una propuesta no debe materializarse con metadatos Backstage inventados.

### Corrección aplicada

- Validación de tipo y contenido antes de continuar.
- Ciclos válidos limitados a `developing`, `test` y `production`.
- El generador rechaza metadatos ausentes.
- Las aclaraciones se muestran antes de ejecutar RAG, generador o evaluador.

## 5. El lifecycle no aprobado podía quedar oculto en una pregunta genérica

### Problema

Un mensaje como `ciclo de vida experimental` podía producir una pregunta genérica aunque el valor prohibido estuviera presente.

### Lección

Los errores específicos deben nombrar el valor concreto que causó el rechazo.

### Corrección aplicada

- Detección de valores como experimental, deprecated, staging, beta, alpha, dev, prod y qa.
- Pregunta explícita con el valor encontrado.
- La validación usa tanto `datos_backstage` como el mensaje actual.

## 6. El último evento SSE podía perderse

### Problema

El evento final podía quedar en el búfer si el stream cerraba sin terminar en doble salto de línea.

### Lección

Un parser SSE debe vaciar su buffer pendiente incluso en el ciclo `done === true`.

### Corrección aplicada

- Normalización de `\r\n` a `\n`.
- Procesamiento obligatorio de los bloques restantes al cerrar.
- Prueba del evento `done` sin terminador final.

## 7. La burbuja del asistente desaparecía al sincronizar SQLite

### Problema

Al recibir `done`, el frontend añadía la burbuja, pero la posterior recarga desde `GET /api/chats/{session_id}` podía reemplazar el estado antes de que el mensaje optimista estuviera visible.

### Lección

La sincronización con el backend debe combinar el dato remoto con el evento ya recibido, no asumir que la primera actualización React sobreviva al reemplazo.

### Corrección aplicada

- Conservación temporal de `assistantText`.
- Comparación contra los mensajes SQLite.
- Fusión de la respuesta pendiente si el backend aún no la refleja.
- Extracción de `proposal.respuesta_usuario` con `message` como respaldo.

## 8. La memoria duplicaba turnos y podía guardar JSON crudo

### Problema

El resumen anterior se concatenaba con los mensajes recientes, acumulando turnos repetidos. Además, las respuestas del asistente podían permanecer serializadas como JSON.

### Lección

La memoria conversacional debe reconstruirse a partir de turnos recientes y no reinyectar el resumen anterior sobre sí mismo.

### Corrección aplicada

- Reconstrucción desde los últimos mensajes.
- Texto plano con `user:` y `assistant:`.
- Deduplicación consecutiva.
- Extracción de `respuesta_usuario` cuando existe JSON heredado.
- Límite de caracteres.

## 9. Una aclaración no es una propuesta ejecutable

### Problema

Un objeto con `requiere_aclaracion: true` podía interpretarse como `last_proposal_json` y habilitar lógica posterior de generación.

### Lección

El dato mostrado al usuario y la propuesta ejecutable son conceptos diferentes.

### Corrección aplicada

- Las aclaraciones se guardan como mensaje y memoria.
- `last_proposal_json` queda en `null` para aclaraciones y rechazos.
- La interfaz no muestra la tarjeta de generación.

## 10. Una propuesta podía aprobarse con respuesta visible vacía

### Problema

El Generador devolvía `respuesta_usuario: ""`, pero el Evaluador aprobaba la estructura. El backend terminaba mostrando:

```text
No fue posible construir una respuesta del asistente.
```

### Lección

Un campo requerido para la comunicación debe validarse igual que los campos estructurales.

### Corrección aplicada

- El prompt del Generador exige una respuesta no vacía.
- El Evaluador debe marcarla inválida si está vacía.
- El normalizador construye una respuesta determinista con nombre, topología y tecnologías reales.

## 11. La telemetría Verbose se estaba persistiendo como trazas detalladas

### Problema

Los payloads completos de agentes y RAG podían insertarse en SQLite mediante `agent_traces`.

### Lección

La telemetría diagnóstica del navegador debe tener un ciclo de vida distinto al de los datos funcionales persistentes.

### Corrección aplicada

- La telemetría enriquecida se envía solo por SSE.
- El historial se conserva en memoria React por `session_id`.
- `GET /api/chats/{session_id}` devuelve `agent_traces: []`.
- Las respuestas y chunks detallados desaparecen al recargar la página.

## 12. El historial Verbose se sobrescribía en cada mensaje

### Problema

El estado previo mantenía únicamente la ejecución actual.

### Lección

Las ejecuciones de una conversación son una colección, no un único estado mutable.

### Corrección aplicada

- Estado `Record<string, VerboseInteractionRun[]>`.
- Numeración incremental por sesión.
- Nueva interacción insertada al inicio.
- Historial conservado al cambiar entre sesiones.
- Botón de limpieza visual por sesión.

## 13. El indicador “En ejecución” quedaba recortado

### Problema

El estado usaba un `Badge` y podía quedar detrás o fuera del espacio disponible.

### Lección

Para etiquetas con texto variable es preferible un componente de contenido en flujo normal, con espacio protegido.

### Corrección aplicada

- Uso de `Chip` HeroUI v3.
- `shrink-0` y `whitespace-nowrap`.
- Contenedor flex con espacio distribuido.
- Tokens semánticos y pulso con soporte de movimiento reducido.

## 14. GitHub podía crear el repositorio remoto pero fallar el push

### Problema

GitHub creó el repositorio vacío, pero rechazó la rama `main` porque el PAT no tenía el scope `workflow` necesario para publicar `.github/workflows/ci.yml`.

### Lección

Crear el repositorio remoto no demuestra que el contenido fue publicado. Se debe verificar rama, commit y contenido remoto.

### Corrección aplicada

- Código de error estable `missing_workflow_scope`.
- Logs sanitizados por etapa.
- Redacción del PAT.
- Estado persistido `github_error` con enlace vacío.
- Detalle técnico visible en el modal.
- Restauración de la URL remota limpia en `finally`.

## 15. El remoto local podía terminar conteniendo credenciales

### Problema

El push requiere una URL autenticada, pero persistirla en `.git/config` expondría el token.

### Lección

Las credenciales temporales deben tener una vida limitada y una limpieza garantizada.

### Corrección aplicada

- URL autenticada solo durante el push.
- Restauración de `https://github.com/<usuario>/<repo>.git` en `finally`.
- Sanitización de logs.

## Principios finales

1. Verificar el valor observado antes de atribuir el problema a caché.
2. Mantener las reglas críticas en código determinista, no solo en prompts.
3. Separar datos persistentes, mensajes visibles y telemetría temporal.
4. Procesar siempre el cierre completo de streams.
5. No confiar en que crear un recurso remoto equivale a publicarlo.
6. Redactar credenciales en excepciones, logs y respuestas visuales.
7. Probar tanto el flujo interno como el endpoint real antes de concluir.
