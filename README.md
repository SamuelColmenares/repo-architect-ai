# Repo Architect AI

Repo Architect AI es una aplicación local para analizar solicitudes de scaffolding, consultar una base de conocimiento RAG, orquestar cuatro agentes de arquitectura, proponer repositorios sin lógica de negocio y materializarlos en disco. También puede publicar los repositorios generados en GitHub cuando las credenciales están configuradas.

## Documentación

- [Arquitectura y reglas del backend](docs/bakend.md)
- [Arquitectura y reglas del frontend](docs/frontend.md)
- [Inicio del proyecto](docs/inicio.md)
- [Funcionamiento funcional](docs/funcional.md)
- [Lecciones aprendidas](docs/lecciones.md)

## Componentes del sistema

- **Backend:** FastAPI, SQLite, Ollama mediante una API compatible con OpenAI, RAG local con Deep Lake y generación de scaffolding.
- **Frontend:** React 19, TypeScript, Vite, React Router, HeroUI v3, Tailwind CSS v4 y Lucide.
- **Persistencia local:** `data/app.db`, `data/uploads/`, `data/deeplake_db/` y `data/generated_repos/`.
- **Prompts:** reglas y metaprompts versionados en `backend/prompts/`.

## Rutas principales

El frontend expone cuatro vistas:

- `/`: chat multiagente y propuesta.
- `/knowledge`: carga e inventario de documentos RAG.
- `/rules`: consulta de reglas y metaprompts.
- `/repositories`: historial de repositorios generados.

## Inicio rápido

La guía completa de configuración y arranque está en [docs/inicio.md](docs/inicio.md).

En resumen, el proyecto requiere:

1. Un entorno Python con las dependencias ya instaladas para el backend.
2. Ollama accesible mediante `OLLAMA_BASE_URL`.
3. El archivo `secrets/.env` configurado a partir de `secrets/.env.example`.
4. Dependencias npm instaladas en `frontend/`.
5. Dos procesos: FastAPI en el puerto 8000 y Vite en el puerto 5173.

## Alcance actual

Las propuestas generadas contienen archivos de configuración y estructura base, no lógica de negocio específica. El backend valida las tecnologías y los metadatos Backstage antes de materializar un repositorio. La observabilidad detallada del flujo se transmite por SSE y se conserva únicamente en memoria de React; no se persiste como telemetría verbose en SQLite.
