# Backend

## Responsabilidad

El backend implementa:

- la API HTTP y el stream SSE;
- la persistencia SQLite;
- el flujo multiagente;
- la carga e indexación de conocimiento;
- la recuperación semántica;
- la validación y materialización de scaffolding;
- la publicación opcional en GitHub.

## Estructura

### `backend/app/config.py`

Define la configuración y las constantes de dominio:

- tecnologías aprobadas;
- ciclos de vida Backstage aprobados;
- mensaje de rechazo de tecnologías;
- rutas principales bajo `data/`;
- valores leídos desde `secrets/.env`.

`get_settings()` crea los directorios de datos necesarios y devuelve una instancia inmutable de `Settings`.

Variables relevantes:

- Ollama: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`.
- Embeddings: `EMBEDDING_MODEL`.
- RAG: `RAG_SIMILARITY_THRESHOLD`, `RAG_TOP_K`.
- Evaluación: `MAX_EVALUATOR_ITERATIONS`.
- GitHub: `GITHUB_TOKEN`, `GITHUB_USERNAME`.
- Identidad Git: `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`.

## Persistencia SQLite

### `backend/app/db.py`

Inicializa `data/app.db` con estas tablas:

- `documents`: metadatos de archivos de conocimiento.
- `chat_sessions`: título, memoria y última propuesta válida.
- `chat_messages`: mensajes de usuario y asistente.
- `agent_traces`: tabla conservada en el esquema, pero el flujo actual no inserta la telemetría verbose en ella.
- `generated_repositories`: repositorios creados, ruta local, URL GitHub y estado.

Las sesiones se relacionan con mensajes mediante claves foráneas. Al eliminar una sesión, SQLite elimina sus mensajes dependientes. Los repositorios relacionados conservan su registro y quedan con `session_id` en `NULL`.

## API FastAPI

### `backend/app/main.py`

Al iniciar:

1. carga la configuración;
2. crea los directorios de datos;
3. inicializa las tablas SQLite;
4. habilita CORS para `http://localhost:5173`.

Endpoints principales:

| Método | Ruta | Función |
|---|---|---|
| GET | `/api/health` | Estado de API, SQLite, documentos y Ollama. |
| GET | `/api/rules` | Reglas obligatorias, opcionales y cuatro metaprompts. |
| GET | `/api/repositories` | Historial de repositorios generados. |
| POST | `/api/knowledge/upload` | Carga e indexación de PDF o Markdown. |
| GET | `/api/knowledge/documents` | Documentos y métricas de conocimiento. |
| GET | `/api/chats` | Lista sesiones. |
| POST | `/api/chats` | Crea una sesión. |
| GET | `/api/chats/{session_id}` | Mensajes, memoria y propuesta válida. |
| POST | `/api/chats/{session_id}/message/stream` | Ejecuta el flujo multiagente por SSE. |
| PATCH | `/api/chats/{session_id}/proposal/optionals` | Actualiza opcionales de una propuesta activa. |
| POST | `/api/chats/{session_id}/generate` | Materializa y publica opcionalmente el repositorio. |

El endpoint de stream usa POST, no `EventSource`. Emite eventos `agent_event`, `done` o `error`.

## Cliente de Ollama

### `backend/app/agents/llm_client.py`

`LLMClient` usa `ChatOpenAI` contra la URL compatible con Ollama configurada.

Características observables:

- modelo por defecto `qwen2.5:7b`;
- temperatura `0.1`;
- respuesta esperada como objeto JSON;
- limpieza de bloques Markdown antes de decodificar;
- un reintento si la primera respuesta no contiene JSON válido;
- error controlado `LLMResponseError` si ambos intentos fallan.

## Orquestación multiagente

### `backend/app/agents/orchestrator.py`

El flujo es secuencial:

1. **Analizador**
   - normaliza tecnologías aprobadas, alias y errores tipográficos;
   - valida `owner`, `lifecycle`, `system` y `description`;
   - genera preguntas técnicas no duplicadas;
   - detiene el flujo si se requieren aclaraciones.
2. **Recuperador**
   - usa `consulta_rag_en`;
   - recupera chunks y embeddings;
   - decide entre `rag` y `llm_fallback`.
3. **Generador**
   - propone topología, tecnologías, árbol y metadatos Backstage;
   - elimina del árbol capacidades excluidas;
   - conserva exactamente los datos Backstage del usuario.
4. **Evaluador**
   - audita las reglas, el contrato y la propuesta;
   - puede producir correcciones hasta `MAX_EVALUATOR_ITERATIONS`.

El payload SSE de cada agente incluye proceso, análisis, respuesta exacta del modelo y duración. Esta telemetría se transmite al frontend, pero no se inserta en SQLite.

Si la propuesta requiere aclaración o rechaza la tecnología, no se guarda como propuesta ejecutable. Solo una propuesta estructurada válida permanece en `last_proposal_json`.

### Reglas de validación deterministas

Python no depende exclusivamente del modelo para:

- reconocer tecnologías aprobadas;
- validar ciclos de vida;
- filtrar preguntas Backstage redundantes;
- garantizar que `respuesta_usuario` no esté vacío;
- conservar los datos Backstage del usuario.

## Memoria conversacional

### `backend/app/agents/memory.py`

La memoria:

- considera por defecto los últimos 8 mensajes;
- limita el resumen a 2000 caracteres;
- elimina JSON heredado de respuestas del asistente;
- reconstruye el resumen como texto plano;
- evita duplicar el mismo turno consecutivo.

## RAG local

### Ingesta: `backend/app/rag/ingest.py`

Acepta:

- PDF con capa de texto;
- Markdown UTF-8 no vacío.

Proceso:

1. calcula SHA-256;
2. rechaza contenido duplicado;
3. extrae texto;
4. divide por páginas usando chunks de 1000 caracteres y solape de 150;
5. genera embeddings normalizados;
6. valida dimensión 384;
7. almacena texto, vector y metadatos en Deep Lake;
8. actualiza el documento SQLite a `indexed`.

Los PDFs sin texto útil se rechazan como documentos no admitidos.

### Recuperación: `backend/app/rag/retriever.py`

La recuperación:

1. genera un embedding de 384 dimensiones;
2. abre `data/deeplake_db/knowledge_base`;
3. calcula similitud coseno;
4. ordena y limita los resultados con `RAG_TOP_K`;
5. usa RAG si el mejor puntaje alcanza `RAG_SIMILARITY_THRESHOLD`;
6. usa `llm_fallback` cuando no hay evidencia suficiente.

## Generación del repositorio

### `backend/app/generator/scaffold.py`

Materializa repositorios en `data/generated_repos/`.

Reglas principales:

- nombre normalizado a kebab-case, máximo 63 caracteres;
- validación de ruta dentro de `generated_repos`;
- sufijo incremental si el nombre ya existe;
- rechazo de tecnologías no aprobadas;
- rechazo de propuestas no aprobadas;
- validación estricta de owner, system, description y lifecycle.

Genera archivos comunes, TechDocs y Backstage:

- `README.md`;
- `.gitignore`;
- `.env.example`;
- `mkdocs.yml`;
- `docs/index.md`;
- `catalog-info.yaml`;
- `docs/openapi.yaml` cuando aplica.

También genera estructuras base para:

- Python/FastAPI;
- Node/TypeScript;
- Java/Spring Boot;
- React/Vite/HeroUI v3/Tailwind v4;
- Angular con SSR.

Las capacidades opcionales se materializan únicamente si no fueron excluidas:

- Docker;
- CI/CD;
- linter y formatter;
- testing;
- OpenAPI.

## Publicación en GitHub

### `backend/app/generator/github_client.py`

Proceso:

1. valida `GITHUB_TOKEN` y `GITHUB_USERNAME`;
2. crea el repositorio con `POST /user/repos`;
3. inicializa Git en `main`;
4. crea el commit inicial;
5. configura temporalmente un remoto autenticado;
6. ejecuta `git push -u origin main`;
7. restaura el remoto limpio en `finally`.

La identidad del commit se pasa con opciones `git -c`, sin modificar configuración global ni local. Los logs redactan credenciales.

Estados registrados:

- `local_only`;
- `published`;
- `github_error`.

Si no existe el scope `workflow` en el PAT clásico, GitHub puede rechazar el push cuando el scaffolding incluye `.github/workflows/ci.yml`.

## Prompts y reglas

`backend/prompts/` contiene:

- `01_analizador.md`;
- `02_recuperador.md`;
- `03_generador.md`;
- `04_evaluador.md`;
- `obligatorias.md`;
- `opcionales.md`.

Los prompts se leen desde disco cada vez que se ejecuta el agente; el orquestador aplica además validaciones deterministas en Python.
