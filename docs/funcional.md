# Funcionamiento funcional

## Vista general

El usuario entra en un shell con cuatro módulos:

1. Chat Multiagente.
2. Conocimiento.
3. Reglas.
4. Repositorios.

El indicador superior consulta periódicamente la salud de FastAPI, SQLite y Ollama.

## Flujo 1: cargar conocimiento

1. El usuario abre `/knowledge`.
2. Selecciona o arrastra un archivo `.pdf` o `.md`.
3. El frontend envía un formulario multiparte a `POST /api/knowledge/upload`.
4. El backend valida la extensión.
5. Calcula SHA-256 para rechazar contenido duplicado.
6. Extrae el texto.
7. Divide el contenido en chunks.
8. Genera embeddings de 384 dimensiones.
9. Persiste vectores y metadatos en Deep Lake.
10. Persiste metadatos y estado en SQLite.
11. La pantalla recarga métricas y catálogo.

Resultados funcionales:

- un PDF escaneado sin texto útil es rechazado;
- un contenido ya indexado recibe estado de duplicado;
- un documento válido queda con estado `indexed`.

## Flujo 2: crear una sesión

Al abrir la aplicación, el frontend consulta `GET /api/chats`.

Si no hay una sesión o el usuario pulsa “Nuevo chat”, se ejecuta `POST /api/chats`. La sesión se guarda con:

- identificador UUID;
- título;
- resumen de memoria;
- propuesta activa;
- fechas.

## Flujo 3: analizar una solicitud

El usuario escribe una necesidad técnica y pulsa Enter o el botón de envío.

El frontend:

1. agrega una burbuja local del usuario;
2. crea una interacción verbose en memoria;
3. abre `POST /api/chats/{session_id}/message/stream`;
4. consume los eventos SSE.

El backend guarda el mensaje del usuario y ejecuta el analizador.

### Validación del analizador

Python normaliza tecnologías detectadas, incluyendo:

- nombres completos;
- nombres parciales;
- alias;
- ciertos errores tipográficos.

Ejemplos aceptados:

- `Python`, `FastAPI`, `py`, `phyton` → `Python/FastAPI`.
- `Java`, `Spring`, `Spring Boot` → `Java/Spring Boot`.

Las tecnologías no reconocidas producen un rechazo con el catálogo permitido.

## Flujo 4: validar Backstage

El analizador extrae exclusivamente lo que aparece en la solicitud o memoria:

- `owner`;
- `lifecycle`;
- `system`;
- `description`;
- `type`.

Python valida que:

- owner y system no sean vacíos o marcadores genéricos;
- description no esté vacía;
- lifecycle sea `developing`, `test` o `production`.

Si faltan datos:

- no se ejecuta el recuperador, generador ni evaluador;
- se guardan mensajes y memoria;
- se emite un `done` con `source_type: clarification`;
- `last_proposal_json` queda en `null`.

Si el usuario escribe un lifecycle no aprobado como `experimental`, `deprecated`, `staging`, `beta`, `alpha`, `dev`, `prod` o `qa`, la respuesta identifica ese valor como no aprobado.

## Flujo 5: recuperar evidencia

Si el análisis está completo:

1. se usa la `consulta_rag_en`;
2. se ejecuta `retrieve()`;
3. se calculan scores de similitud coseno;
4. se envían chunks al agente recuperador;
5. el agente devuelve un resumen y una lista de chunks usados.

El stream incluye:

- consulta;
- origen;
- dimensión y muestra del embedding;
- chunks;
- archivo, página, similitud e identificador;
- resumen del agente;
- JSON exacto del modelo.

## Flujo 6: generar y evaluar

El generador propone:

- topología `monorepo` o `multirepo`;
- justificación;
- nombre;
- tecnologías;
- opcionales;
- árbol de archivos;
- metadatos Backstage.

El orquestador normaliza la propuesta y conserva los datos Backstage del usuario. Si `respuesta_usuario` viene vacía, crea un resumen determinista con los datos de la propuesta.

El evaluador comprueba:

- lista cerrada de tecnologías;
- convenciones;
- archivos obligatorios;
- Backstage;
- lifecycle;
- topología;
- opcionales;
- evidencia;
- contrato JSON;
- texto de respuesta no vacío.

Puede haber hasta tres rondas, según `MAX_EVALUATOR_ITERATIONS`.

## Flujo 7: observabilidad Verbose

El frontend conserva por sesión:

- número de interacción;
- fecha;
- mensaje del usuario;
- estado;
- agentes y sus iteraciones;
- payloads RAG;
- errores.

Esta información:

- aparece en la pestaña “Ejecución en vivo (Verbose)”;
- permite abrir agentes, chunks y JSON;
- se mantiene al cambiar entre sesiones durante la misma carga;
- se elimina al recargar la página;
- no se guarda en SQLite;
- no se guarda en `localStorage`.

## Flujo 8: revisar una propuesta

La propuesta visible muestra:

- topología y justificación;
- tecnologías;
- árbol de archivos;
- metadatos Backstage;
- capacidades opcionales.

Las casillas de opcionales llaman a `PATCH /api/chats/{session_id}/proposal/optionals`. El backend actualiza:

- `opcionales_incluidas`;
- `excluded_optionals`;
- el árbol de archivos.

## Flujo 9: generar y publicar un repositorio

El modal de confirmación permite:

- editar el nombre;
- publicar o no en GitHub;
- seleccionar repositorio privado o público.

Al confirmar:

1. `POST /api/chats/{session_id}/generate`;
2. el backend lee `last_proposal_json`;
3. `generate_scaffold()` crea la estructura;
4. si se solicita publicación, `publish_repository()` crea el repositorio remoto;
5. Git inicializa `main`, crea el commit y realiza el push;
6. el remoto local vuelve a una URL sin token;
7. se registra el resultado en `generated_repositories`.

Estados:

- `local_only`: creado en disco.
- `published`: creado en disco y publicado.
- `github_error`: creado en disco, pero falló la publicación.

Cuando falla GitHub, la respuesta incluye:

- código de error;
- mensaje;
- logs sanitizados;
- ruta local;
- archivos;
- catálogo YAML.

El frontend muestra estos datos en el modal.

## Flujo 10: revisar repositorios generados

La vista `/repositories` consume `GET /api/repositories`.

Muestra el historial persistido y permite abrir el repositorio en GitHub cuando `github_url` existe.

## Flujo 11: consultar reglas

La vista `/rules` consume `GET /api/rules`.

Los archivos se leen directamente desde `backend/prompts/`, por lo que el contenido mostrado refleja el estado actual en disco.
