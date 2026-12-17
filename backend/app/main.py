"""Expone la API FastAPI para conocimiento RAG y chat multiagente."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.app.agents.orchestrator import (
    AgentOrchestrator,
    update_active_optionals,
)
from backend.app.config import get_settings
from backend.app.db import (
    create_chat_session,
    create_generated_repository,
    get_chat_session,
    get_knowledge_stats,
    init_db,
    list_chat_messages,
    list_chat_sessions,
    list_generated_repositories,
)
from backend.app.generator.github_client import (
    GitHubPublishError,
    publish_repository,
)
from backend.app.generator.scaffold import ScaffoldError, generate_scaffold
from backend.app.rag.ingest import (
    DuplicateDocumentError,
    UnsupportedDocumentError,
    ingest_file,
    list_knowledge_documents,
)


class ChatCreateRequest(BaseModel):
    """Representa una solicitud opcional de creación de sesión.

    Args:
        title: Título visible de la nueva sesión.

    Returns:
        Un modelo validado para crear una sesión.

    Raises:
        pydantic.ValidationError: Si el título no tiene un tipo válido.
    """

    title: str | None = Field(
        default=None, description="Título visible de la sesión"
    )


class ChatMessageRequest(BaseModel):
    """Representa un mensaje enviado al flujo multiagente.

    Args:
        message: Solicitud del usuario.
        excluded_optionals: Capacidades opcionales descartadas.

    Returns:
        Un modelo validado para ejecutar el flujo multiagente.

    Raises:
        pydantic.ValidationError: Si falta el mensaje o los campos son inválidos.
    """

    message: str = Field(min_length=1)
    excluded_optionals: list[str] = Field(default_factory=list)


class ProposalOptionalsRequest(BaseModel):
    """Representa una actualización de funcionalidades opcionales.

    Args:
        excluded_optionals: Identificadores que deben excluirse.

    Returns:
        Un modelo validado para actualizar una propuesta activa.

    Raises:
        pydantic.ValidationError: Si los identificadores no tienen un tipo válido.
    """

    excluded_optionals: list[str] = Field(default_factory=list)


class GenerateRepositoryRequest(BaseModel):
    """Representa la confirmación final de generación de un repositorio.

    Args:
        repo_name: Nombre opcional ajustado por el usuario.
        excluded_optionals: Capacidades que no deben materializarse.
        publish_to_github: Si debe publicarse el repositorio remoto.
        private_repo: Si el repositorio remoto debe ser privado.

    Returns:
        Un modelo validado para ejecutar la generación.

    Raises:
        pydantic.ValidationError: Si los campos no tienen tipos válidos.
    """

    repo_name: str | None = None
    excluded_optionals: list[str] = Field(default_factory=list)
    publish_to_github: bool = True
    private_repo: bool = True


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncGenerator[None, None]:
    """Inicializa recursos persistentes durante el ciclo de vida de FastAPI.

    Args:
        _application: Instancia de la aplicación que inicia.

    Returns:
        Iterador asíncrono del contexto de vida.

    Raises:
        sqlite3.Error: Si el esquema SQLite no puede inicializarse.
        OSError: Si los directorios de datos no pueden crearse.
    """

    get_settings()
    init_db()
    _application.state.sqlite_initialized = True
    yield


app = FastAPI(
    title="Repo Architect AI",
    version="1.0.0",
    description="RAG local y arquitectura multiagente trazable.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _ollama_available() -> bool:
    """Comprueba si la API compatible de Ollama responde."""

    settings = get_settings()
    try:
        response = requests.get(
            f"{settings.ollama_base_url.rstrip('/')}/models",
            timeout=1.5,
        )
        return response.ok
    except requests.RequestException:
        return False


def _sse_events(
    session_id: str,
    message: str,
    excluded_optionals: list[str],
) -> Iterator[str]:
    """Ejecuta el orquestador y serializa cada evento como SSE."""

    try:
        orchestrator = AgentOrchestrator()
        for event in orchestrator.run(
            session_id,
            message,
            excluded_optionals,
        ):
            event_name = str(event.get("event", "message"))
            data = json.dumps(event, ensure_ascii=False)
            yield f"event: {event_name}\ndata: {data}\n\n"
    except Exception as error:
        payload = {
            "event": "error",
            "error_type": type(error).__name__,
            "message": str(error),
        }
        yield f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Informa el estado de la API, SQLite, documentos y Ollama.

    Args:
        Ninguno.

    Returns:
        Estado individual de los componentes y conteo de documentos.

    Raises:
        HTTPException: Si la base SQLite no responde.
    """

    try:
        stats = get_knowledge_stats()
    except Exception as error:
        raise HTTPException(
            status_code=503, detail=f"SQLite no disponible: {error}"
        ) from error
    return {
        "status": "ok",
        "api": True,
        "sqlite": True,
        "documents": stats["total_documents"],
        "ollama_available": _ollama_available(),
    }


@app.get("/api/rules")
def rules() -> dict[str, Any]:
    """Devuelve las reglas vigentes y los cuatro metaprompts del sistema.

    Args:
        Ninguno.

    Returns:
        Reglas obligatorias, opcionales y metaprompts con nombre y contenido.

    Raises:
        HTTPException: Si algún archivo requerido no puede leerse.
    """

    prompts_dir = Path(__file__).resolve().parents[1] / "prompts"
    filenames = (
        "obligatorias.md",
        "opcionales.md",
        "01_analizador.md",
        "02_recuperador.md",
        "03_generador.md",
        "04_evaluador.md",
    )
    try:
        contents = {
            filename: (prompts_dir / filename).read_text(encoding="utf-8")
            for filename in filenames
        }
    except OSError as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible leer las reglas: {error}"
        ) from error
    return {
        "obligatorias": {
            "filename": "obligatorias.md",
            "content": contents["obligatorias.md"],
        },
        "opcionales": {
            "filename": "opcionales.md",
            "content": contents["opcionales.md"],
        },
        "metaprompts": [
            {"filename": filename, "content": contents[filename]}
            for filename in filenames[2:]
        ],
    }


@app.get("/api/repositories")
def repositories() -> list[dict[str, Any]]:
    """Lista los repositorios generados registrados en SQLite.

    Args:
        Ninguno.

    Returns:
        Repositorios serializados desde el más reciente.

    Raises:
        HTTPException: Si SQLite no puede consultar los repositorios.
    """

    try:
        return [dict(repository) for repository in list_generated_repositories()]
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"No fue posible listar los repositorios: {error}",
        ) from error


@app.post("/api/knowledge/upload")
async def upload_knowledge(file: UploadFile = File(...)) -> dict[str, Any]:
    """Guarda e indexa un archivo PDF o Markdown.

    Args:
        file: Archivo multiparte recibido por la API.

    Returns:
        Metadatos del documento indexado.

    Raises:
        HTTPException: Si falta nombre, el tipo es inválido, el documento es
            duplicado o la ingesta no puede completarse.
    """

    filename = Path(file.filename or "").name
    if not filename:
        raise HTTPException(status_code=400, detail="El archivo no tiene nombre.")
    if Path(filename).suffix.lower() not in {".pdf", ".md"}:
        raise HTTPException(
            status_code=400,
            detail="Solo se admiten archivos .pdf y .md.",
        )
    destination = get_settings().uploads_dir / filename
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                output.write(chunk)
        document = ingest_file(destination)
    except DuplicateDocumentError as error:
        raise HTTPException(
            status_code=409,
            detail={"message": str(error), "document": error.document},
        ) from error
    except (UnsupportedDocumentError, UnicodeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible indexar el documento: {error}"
        ) from error
    finally:
        await file.close()
    return {"document": document}


@app.get("/api/knowledge/documents")
def knowledge_documents() -> dict[str, Any]:
    """Lista documentos y métricas agregadas de conocimiento.

    Args:
        Ninguno.

    Returns:
        Documentos, total de documentos, fragmentos y páginas.

    Raises:
        HTTPException: Si SQLite no puede consultar los documentos.
    """

    try:
        result = list_knowledge_documents()
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"No fue posible consultar la base de conocimiento: {error}",
        ) from error
    return {
        "documents": result["documents"],
        "total_documents": result["stats"]["total_documents"],
        "total_chunks": result["stats"]["total_chunks"],
        "total_pages": result["stats"]["total_pages"],
    }


@app.get("/api/chats")
def chats() -> list[dict[str, Any]]:
    """Lista las sesiones de chat por fecha de actualización descendente.

    Args:
        Ninguno.

    Returns:
        Sesiones serializadas como diccionarios.

    Raises:
        HTTPException: Si SQLite no puede consultar las sesiones.
    """

    try:
        return [dict(session) for session in list_chat_sessions()]
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible listar los chats: {error}"
        ) from error


@app.post("/api/chats")
def create_chat(request: ChatCreateRequest | None = None) -> dict[str, Any]:
    """Crea una sesión nueva de conversación.

    Args:
        request: Título opcional para la sesión.

    Returns:
        Sesión recién creada.

    Raises:
        HTTPException: Si SQLite no puede crear la sesión.
    """

    title = (request.title if request else None) or "Nueva arquitectura"
    try:
        return dict(create_chat_session(title=title.strip()))
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible crear el chat: {error}"
        ) from error


@app.get("/api/chats/{session_id}")
def chat_detail(session_id: str) -> dict[str, Any]:
    """Devuelve historial, memoria, propuesta y trazas de una sesión.

    Args:
        session_id: Identificador de la sesión.

    Returns:
        Estado completo persistido de la sesión.

    Raises:
        HTTPException: Si la sesión no existe o SQLite falla.
    """

    try:
        session = dict(get_chat_session(session_id))
        messages = [dict(message) for message in list_chat_messages(session_id)]
        proposal = (
            json.loads(str(session["last_proposal_json"]))
            if session["last_proposal_json"]
            else None
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible leer el chat: {error}"
        ) from error
    return {
        "session": session,
        "messages": messages,
        "memory_summary": session["memory_summary"],
        "last_proposal_json": proposal,
        "agent_traces": [],
    }


@app.post("/api/chats/{session_id}/message/stream")
def stream_message(
    session_id: str, request: ChatMessageRequest
) -> StreamingResponse:
    """Transmite por SSE la ejecución completa de los agentes.

    Args:
        session_id: Sesión de chat receptora.
        request: Mensaje y capacidades opcionales descartadas.

    Returns:
        Respuesta de eventos ``text/event-stream``.

    Raises:
        HTTPException: Si la sesión no existe antes de iniciar el flujo.
    """

    try:
        get_chat_session(session_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return StreamingResponse(
        _sse_events(
            session_id,
            request.message,
            request.excluded_optionals,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chats/{session_id}/generate")
def generate_repository(
    session_id: str, request: GenerateRepositoryRequest | None = None
) -> dict[str, Any]:
    """Materializa, publica opcionalmente y registra la propuesta de una sesión.

    Args:
        session_id: Sesión cuya última propuesta aprobada se materializará.
        request: Opciones finales de nombre, publicación y privacidad.

    Returns:
        Resultado de generación con ruta, archivos, catálogo y estado.

    Raises:
        HTTPException: Si la sesión, propuesta, scaffolding o GitHub fallan.
    """

    options = request or GenerateRepositoryRequest()
    try:
        session = get_chat_session(session_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    serialized = session["last_proposal_json"]
    if not serialized:
        raise HTTPException(
            status_code=422,
            detail="La sesión no tiene una propuesta aprobada para generar.",
        )
    try:
        proposal = json.loads(str(serialized))
        if not isinstance(proposal, dict):
            raise ValueError("La propuesta persistida no es un objeto JSON válido.")
        proposal_exclusions = proposal.get("excluded_optionals", [])
        exclusions = (
            options.excluded_optionals
            if request is not None
            else (
                list(proposal_exclusions)
                if isinstance(proposal_exclusions, list)
                else []
            )
        )
        settings = get_settings()
        scaffold = generate_scaffold(
            proposal=proposal,
            excluded_optionals=exclusions,
            github_username=settings.github_username,
            repo_name=options.repo_name,
        )
    except (json.JSONDecodeError, ValueError, ScaffoldError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"No fue posible generar el scaffolding: {error}",
        ) from error

    technologies = [
        str(technology)
        for technology in proposal.get("tecnologias", [])
        if isinstance(technology, str)
    ]
    topology = str(proposal.get("topologia") or "")
    github_url: str | None = None
    status = "local_only"
    if options.publish_to_github:
        try:
            catalog_metadata = proposal.get("metadatos_service_catalog")
            description = (
                str(catalog_metadata.get("description"))
                if isinstance(catalog_metadata, dict)
                and catalog_metadata.get("description")
                else f"Scaffolding generado para {scaffold['repo_name']}"
            )
            publication = publish_repository(
                local_path=scaffold["local_path"],
                repo_name=scaffold["repo_name"],
                description=description,
                private=options.private_repo,
            )
            github_url = publication["github_url"]
            status = "published"
        except GitHubPublishError as error:
            create_generated_repository(
                session_id=session_id,
                repo_name=scaffold["repo_name"],
                topology=topology,
                technologies=technologies,
                excluded_optionals=exclusions,
                local_path=scaffold["local_path"],
                github_url=None,
                status="github_error",
            )
            raise HTTPException(
                status_code=502,
                detail={
                    "message": str(error),
                    "error_code": error.code,
                    "logs": error.logs,
                    "repo_name": scaffold["repo_name"],
                    "local_path": scaffold["local_path"],
                    "github_url": None,
                    "status": "github_error",
                    "files_created": scaffold["files_created"],
                    "catalog_info_yaml": scaffold["catalog_info_yaml"],
                },
            ) from error
    create_generated_repository(
        session_id=session_id,
        repo_name=scaffold["repo_name"],
        topology=topology,
        technologies=technologies,
        excluded_optionals=exclusions,
        local_path=scaffold["local_path"],
        github_url=github_url,
        status=status,
    )
    return {
        "repo_name": scaffold["repo_name"],
        "local_path": scaffold["local_path"],
        "github_url": github_url,
        "status": status,
        "files_created": scaffold["files_created"],
        "catalog_info_yaml": scaffold["catalog_info_yaml"],
    }


@app.patch("/api/chats/{session_id}/proposal/optionals")
def patch_proposal_optionals(
    session_id: str, request: ProposalOptionalsRequest
) -> dict[str, Any]:
    """Recalcula la propuesta activa al aplicar exclusiones opcionales.

    Args:
        session_id: Sesión cuya propuesta activa se modificará.
        request: Identificadores opcionales que deben quedar excluidos.

    Returns:
        Propuesta estructurada actualizada.

    Raises:
        HTTPException: Si la sesión, propuesta u opcional no son válidos.
    """

    try:
        proposal = update_active_optionals(
            session_id, request.excluded_optionals
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(
            status_code=500, detail=f"No fue posible actualizar la propuesta: {error}"
        ) from error
    return {"proposal": proposal}
