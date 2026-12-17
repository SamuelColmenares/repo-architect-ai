# Frontend

## Tecnologías

El frontend usa:

- React 19;
- TypeScript;
- Vite;
- React Router;
- HeroUI v3;
- Tailwind CSS v4;
- Lucide React.

Las versiones principales y los scripts están definidos en `frontend/package.json`.

## Entrada y navegación

### `frontend/src/main.tsx`

Monta React con `BrowserRouter` y `ThemeProvider`.

### `frontend/src/App.tsx`

Declara cuatro rutas:

- `/`: `ChatPage`;
- `/knowledge`: `KnowledgePage`;
- `/rules`: `RulesPage`;
- `/repositories`: `RepositoriesPage`.

Todas se renderizan dentro de `AppShell`.

## Shell de aplicación

### `frontend/src/components/AppShell.tsx`

Proporciona:

- barra lateral fija y colapsable en escritorio;
- menú móvil;
- navegación entre las cuatro vistas;
- selector de tema;
- indicador de salud de API y Ollama cada 10 segundos.

### `frontend/src/hooks/useHealth.ts`

Consulta `GET /api/health` al montar el componente y cada 10 segundos. Normaliza el resultado a:

- `healthy`;
- `degraded`;
- `offline`;
- `loading`.

## Tema y diseño

### `frontend/src/context/ThemeContext.tsx`

Persiste el tema claro u oscuro en `localStorage` y actualiza `data-theme`, `class="dark"` o `class="light"` en el documento.

### `frontend/src/styles/tokens.css`

Define:

- temas oscuro y claro;
- colores de fondo, superficie, borde y marca;
- colores independientes para éxito, advertencia y error;
- fuentes Inter y JetBrains Mono;
- radios;
- espaciado.

Los tokens se conectan a variables de HeroUI y a Tailwind mediante `@theme inline`.

### `frontend/src/index.css`

Importa Tailwind antes de `@heroui/styles`, incorpora los tokens y define microinteracciones:

- entrada suave;
- pulso sobrio;
- transiciones;
- reducción de movimiento mediante `prefers-reduced-motion`.

## Capa de API

### `frontend/src/services/api.ts`

Implementa las funciones HTTP tipadas para salud, reglas, repositorios, conocimiento, chats, opcionales y generación.

El stream de mensajes usa `fetch` con `ReadableStream`, porque el backend requiere un POST. El parser:

- normaliza CRLF;
- separa bloques SSE;
- procesa el evento final aunque el último bloque no termine con doble salto de línea.

### `frontend/src/types/api.ts`

Define los contratos para:

- sesiones y mensajes;
- propuestas;
- documentos;
- repositorios;
- reglas;
- eventos SSE;
- telemetría verbose;
- solicitudes y respuestas de generación.

## Chat y propuesta

### `frontend/src/pages/ChatPage.tsx`

Es la vista principal. Contiene:

- lista de sesiones;
- creación de chat;
- historial de mensajes;
- envío por Enter y salto de línea con Shift+Enter;
- procesamiento incremental SSE;
- edición de capacidades opcionales;
- visualización de propuesta;
- modal de generación local y GitHub.

Al enviar un mensaje:

1. añade el mensaje local del usuario;
2. crea una interacción verbose en memoria;
3. consume el stream SSE;
4. actualiza el mensaje del asistente al recibir `done`;
5. recarga la sesión desde `GET /api/chats/{session_id}`;
6. marca la interacción como completada o con error.

El estado verbose se almacena en `Record<sessionId, runs[]>` dentro del componente. No usa `localStorage` ni backend, por lo que desaparece al recargar la página.

Una aclaración no se considera propuesta ejecutable y no muestra la tarjeta de creación de repositorio.

### Confirmación de repositorio

El modal permite:

- editar el nombre en kebab-case;
- activar o desactivar publicación GitHub;
- seleccionar repositorio privado o público;
- confirmar la generación.

La respuesta muestra:

- nombre;
- ruta local;
- enlace GitHub;
- archivos generados;
- `catalog-info.yaml`;
- error y logs sanitizados si falla GitHub.

## Observabilidad Verbose

### `frontend/src/components/VerbosePanel.tsx`

Agrupa telemetría por interacción del usuario:

- número y hora;
- estado;
- mensaje original;
- agentes y rondas;
- proceso;
- análisis;
- respuesta JSON del modelo;
- duración.

Para RAG muestra:

- consulta;
- origen;
- dimensión y muestra del embedding;
- resumen de evidencia;
- chunks con archivo, página, similitud y texto.

Incluye:

- copia del JSON;
- scroll controlado;
- expansión de interacción;
- expansión de agentes y chunks;
- botón “Limpiar traza visual”.

## Base de conocimiento

### `frontend/src/pages/KnowledgePage.tsx`

Permite:

- arrastrar y soltar o seleccionar `.pdf` y `.md`;
- mostrar métricas de documentos, chunks, páginas y caracteres;
- listar documentos;
- mostrar errores de duplicidad o ingesta;
- informar que los PDF deben contener texto digital.

## Reglas

### `frontend/src/pages/RulesPage.tsx`

Consulta `GET /api/rules` y muestra:

- `obligatorias.md`;
- `opcionales.md`;
- los cuatro metaprompts.

Los contenidos son solo lectura y pueden copiarse.

## Historial de repositorios

### `frontend/src/pages/RepositoriesPage.tsx`

Consulta `GET /api/repositories` y presenta:

- nombre;
- topología;
- tecnologías;
- opcionales excluidos;
- ruta local;
- enlace GitHub;
- estado;
- fecha.

Estados visuales principales:

- `published`;
- `local_only`;
- `github_error`.

## Configuración Vite

### `frontend/vite.config.ts`

- Puerto 5173.
- Puerto estricto.
- Proxy local `/api` hacia `http://localhost:8000`.
- División manual del bundle para React, HeroUI e iconos.

`VITE_API_BASE_URL` puede configurarse en `frontend/.env`. Si se deja vacío, la aplicación usa las rutas relativas y el proxy Vite.
