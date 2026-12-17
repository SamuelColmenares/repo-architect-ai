# Inicio del proyecto

## Requisitos observados

Para ejecutar el proyecto se necesita:

- Python 3.12 o un entorno compatible con el código y sus tipos `X | Y`;
- Git;
- Node.js y npm;
- Ollama accesible desde el backend;
- el modelo `qwen2.5:7b`, o el modelo configurado en `OLLAMA_MODEL`;
- las dependencias Python importadas por `backend/`;
- las dependencias npm declaradas en `frontend/package.json`.

El repositorio no contiene actualmente un manifiesto raíz de dependencias Python como `requirements.txt` o `pyproject.toml`. Por esa razón esta guía no inventa un comando único de instalación Python. El entorno debe disponer de los paquetes importados por el backend, entre ellos FastAPI, Pydantic, Requests, LangChain OpenAI, LangChain HuggingFace, Deep Lake, NumPy, pypdf y PyYAML.

## 1. Configurar backend

Desde la raíz, copiar la plantilla:

```powershell
Copy-Item secrets/.env.example secrets/.env
```

Editar `secrets/.env`.

Configuración mínima para desarrollo sin publicación:

```dotenv
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen2.5:7b
EMBEDDING_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
RAG_SIMILARITY_THRESHOLD=0.35
RAG_TOP_K=5
MAX_EVALUATOR_ITERATIONS=3
GITHUB_TOKEN=
GITHUB_USERNAME=
HF_HUB_DISABLE_SYMLINKS_WARNING=1
GIT_AUTHOR_NAME=scafolding-ia-user
GIT_AUTHOR_EMAIL=scafolding-ia-user@users.noreply.github.com
```

Para publicar en GitHub se deben completar:

```dotenv
GITHUB_TOKEN=<PAT>
GITHUB_USERNAME=<usuario>
```

Si el scaffolding incluye `.github/workflows/ci.yml`, el token debe permitir crear o actualizar workflows. El frontend también muestra el detalle sanitizado cuando el push falla.

## 2. Iniciar Ollama

Ollama debe estar ejecutándose y responder en la URL configurada. El backend consulta:

```text
<OLLAMA_BASE_URL>/models
```

Por defecto:

```text
http://localhost:11434/v1/models
```

El modelo configurado debe estar disponible en Ollama.

## 3. Instalar dependencias frontend

Desde la raíz:

```powershell
Set-Location frontend
npm install
```

El repositorio ya incluye `frontend/package-lock.json`.

## 4. Configurar URL frontend

Para usar el backend local, copiar si se desea:

```powershell
Copy-Item frontend/.env.example frontend/.env
```

Contenido disponible:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

Vite también define un proxy para `/api` hacia `http://localhost:8000`. Si `VITE_API_BASE_URL` no se configura, las rutas relativas pueden usar ese proxy durante desarrollo.

## 5. Iniciar backend

Desde la raíz del proyecto, con el entorno Python correcto:

```powershell
python -m uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

En este repositorio también se ha usado un entorno Conda existente durante desarrollo, pero su ruta es local a la máquina de desarrollo y no forma parte de la configuración portable del proyecto.

Al iniciar, FastAPI crea:

- `data/app.db`;
- `data/deeplake_db/`;
- `data/uploads/`;
- `data/generated_repos/`.

Comprobar:

```text
http://localhost:8000/api/health
```

## 6. Iniciar frontend

En otra terminal:

```powershell
Set-Location frontend
npm run dev
```

Abrir:

```text
http://localhost:5173
```

Vite usa puerto estricto 5173.

## Compilación frontend

```powershell
Set-Location frontend
npm run build
```

## Verificación backend

```powershell
python -m compileall backend
```

## Orden de arranque recomendado

1. Ollama.
2. Backend FastAPI.
3. Frontend Vite.
4. Abrir `http://localhost:5173`.

## Persistencia local

La aplicación usa datos locales bajo `data/`:

- SQLite: `data/app.db`;
- PDFs y Markdown cargados: `data/uploads/`;
- vectores Deep Lake: `data/deeplake_db/`;
- scaffolding generado: `data/generated_repos/`.

La telemetría verbose de los agentes no se guarda en SQLite ni en `localStorage`; permanece en memoria de la pestaña React hasta que se recarga.
