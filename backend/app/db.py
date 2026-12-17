"""Gestiona la persistencia SQLite de documentos, sesiones, mensajes y trazas."""

import json
import sqlite3
from typing import Any
from uuid import uuid4

from backend.app.config import get_settings


def _connect() -> sqlite3.Connection:
    """Abre una conexión configurada con la base de datos de la aplicación.

    Returns:
        Una conexión SQLite con filas accesibles por nombre.

    Raises:
        sqlite3.Error: Si la conexión con la base de datos no puede establecerse.
    """

    settings = get_settings()
    connection = sqlite3.connect(settings.database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _inserted_id(lastrowid: int | None) -> int:
    """Valida y devuelve el identificador generado por una inserción.

    Args:
        lastrowid: Identificador informado por SQLite.

    Returns:
        El identificador entero generado.

    Raises:
        RuntimeError: Si SQLite no informa un identificador de fila.
    """

    if lastrowid is None:
        raise RuntimeError("SQLite no informó el identificador creado.")
    return lastrowid


def init_db() -> None:
    """Crea las tablas e índices requeridos si todavía no existen.

    Raises:
        sqlite3.Error: Si el esquema no puede crearse.
        OSError: Si el directorio de datos no puede crearse.
    """

    statements = (
        """
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            file_type TEXT NOT NULL,
            sha256 TEXT NOT NULL UNIQUE,
            pages INTEGER,
            chunks_count INTEGER NOT NULL DEFAULT 0,
            total_chars INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            memory_summary TEXT NOT NULL DEFAULT '',
            last_proposal_json TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS agent_traces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            message_id INTEGER,
            agent_name TEXT NOT NULL,
            iteration INTEGER NOT NULL,
            source_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            duration_ms INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY (message_id) REFERENCES chat_messages(id) ON DELETE SET NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS generated_repositories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            repo_name TEXT NOT NULL,
            topology TEXT NOT NULL,
            technologies_json TEXT NOT NULL DEFAULT '[]',
            excluded_optionals_json TEXT NOT NULL DEFAULT '[]',
            local_path TEXT NOT NULL,
            github_url TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE SET NULL
        )
        """,
    )
    with _connect() as connection:
        for statement in statements:
            connection.execute(statement)


def create_document(
    filename: str,
    file_type: str,
    sha256: str,
    pages: int | None,
    chunks_count: int,
    total_chars: int,
    status: str,
) -> sqlite3.Row:
    """Crea y devuelve un documento indexable.

    Args:
        filename: Nombre original del archivo.
        file_type: Tipo o extensión del archivo.
        sha256: Huella SHA-256 única del contenido.
        pages: Número de páginas, o ``None`` si no aplica.
        chunks_count: Número de fragmentos generados.
        total_chars: Cantidad total de caracteres procesados.
        status: Estado actual del procesamiento.

    Returns:
        La fila del documento creado.

    Raises:
        sqlite3.Error: Si la inserción falla.
        RuntimeError: Si SQLite no informa el identificador creado.
    """

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO documents (
                filename, file_type, sha256, pages, chunks_count, total_chars, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (filename, file_type, sha256, pages, chunks_count, total_chars, status),
        )
        identifier = _inserted_id(cursor.lastrowid)
    return get_document(identifier)


def get_document(document_id: int) -> sqlite3.Row:
    """Obtiene un documento por su identificador.

    Args:
        document_id: Identificador del documento.

    Returns:
        La fila del documento encontrado.

    Raises:
        LookupError: Si no existe el documento solicitado.
        sqlite3.Error: Si la consulta falla.
    """

    row = _get_row("documents", document_id)
    if row is None:
        raise LookupError(f"No existe el documento {document_id}.")
    return row


def list_documents() -> list[sqlite3.Row]:
    """Lista todos los documentos desde el más reciente.

    Returns:
        Lista de filas de documentos.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        return list(connection.execute("SELECT * FROM documents ORDER BY id DESC"))


def get_document_by_sha256(sha256: str) -> sqlite3.Row | None:
    """Busca un documento por su huella SHA-256.

    Args:
        sha256: Huella hexadecimal del contenido del documento.

    Returns:
        La fila encontrada o ``None`` cuando el documento no existe.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        return connection.execute(
            "SELECT * FROM documents WHERE sha256 = ?", (sha256,)
        ).fetchone()


def get_knowledge_stats() -> dict[str, int]:
    """Calcula estadísticas agregadas de la base de conocimiento.

    Returns:
        Un diccionario con documentos, fragmentos y páginas totales.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        row = connection.execute(
            """
            SELECT
                COUNT(*) AS total_documents,
                COALESCE(SUM(chunks_count), 0) AS total_chunks,
                COALESCE(SUM(COALESCE(pages, 0)), 0) AS total_pages
            FROM documents
            """
        ).fetchone()
    if row is None:
        return {"total_documents": 0, "total_chunks": 0, "total_pages": 0}
    return {
        "total_documents": int(row["total_documents"]),
        "total_chunks": int(row["total_chunks"]),
        "total_pages": int(row["total_pages"]),
    }


def update_document(document_id: int, **fields: Any) -> sqlite3.Row:
    """Actualiza campos permitidos de un documento.

    Args:
        document_id: Identificador del documento.
        **fields: Valores de ``filename``, ``file_type``, ``sha256``, ``pages``,
            ``chunks_count``, ``total_chars`` o ``status``.

    Returns:
        La fila actualizada del documento.

    Raises:
        LookupError: Si el documento no existe.
        ValueError: Si no se proporcionan campos o alguno no es editable.
        sqlite3.Error: Si la actualización falla.
    """

    _update_row(
        "documents",
        document_id,
        fields,
        {
            "filename",
            "file_type",
            "sha256",
            "pages",
            "chunks_count",
            "total_chars",
            "status",
        },
    )
    return get_document(document_id)


def delete_document(document_id: int) -> bool:
    """Elimina un documento por su identificador.

    Args:
        document_id: Identificador del documento.

    Returns:
        ``True`` cuando se eliminó una fila.

    Raises:
        sqlite3.Error: Si la eliminación falla.
    """

    return _delete_row("documents", document_id)


def create_chat_session(
    title: str,
    memory_summary: str = "",
    last_proposal_json: str | None = None,
) -> sqlite3.Row:
    """Crea y devuelve una sesión de chat.

    Args:
        title: Título visible de la sesión.
        memory_summary: Resumen actual de la memoria conversacional.
        last_proposal_json: Última propuesta serializada en JSON.
    Returns:
        La fila de la sesión creada.

    Raises:
        sqlite3.Error: Si la inserción falla.
    """

    identifier = str(uuid4())
    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO chat_sessions (
                id, title, memory_summary, last_proposal_json
            ) VALUES (?, ?, ?, ?)
            """,
            (identifier, title, memory_summary, last_proposal_json),
        )
    return get_chat_session(identifier)


def get_chat_session(session_id: str) -> sqlite3.Row:
    """Obtiene una sesión de chat por su UUID.

    Args:
        session_id: Identificador de la sesión.

    Returns:
        La fila de la sesión encontrada.

    Raises:
        LookupError: Si no existe la sesión solicitada.
        sqlite3.Error: Si la consulta falla.
    """

    row = _get_row("chat_sessions", session_id)
    if row is None:
        raise LookupError(f"No existe la sesión {session_id}.")
    return row


def list_chat_sessions() -> list[sqlite3.Row]:
    """Lista sesiones de chat desde la actualizada más recientemente.

    Returns:
        Lista de filas de sesiones.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        return list(
            connection.execute(
                "SELECT * FROM chat_sessions ORDER BY updated_at DESC, id DESC"
            )
        )


def update_chat_session(session_id: str, **fields: Any) -> sqlite3.Row:
    """Actualiza campos permitidos de una sesión de chat.

    Args:
        session_id: Identificador de la sesión.
        **fields: Valores de ``title``, ``memory_summary`` o
            ``last_proposal_json``.

    Returns:
        La fila actualizada de la sesión.

    Raises:
        LookupError: Si la sesión no existe.
        ValueError: Si no hay campos o alguno no es editable.
        sqlite3.Error: Si la actualización falla.
    """

    _update_row(
        "chat_sessions",
        session_id,
        fields,
        {"title", "memory_summary", "last_proposal_json"},
        extra_assignments=["updated_at = CURRENT_TIMESTAMP"],
    )
    return get_chat_session(session_id)


def delete_chat_session(session_id: str) -> bool:
    """Elimina una sesión y sus registros dependientes.

    Args:
        session_id: Identificador de la sesión.

    Returns:
        ``True`` cuando se eliminó una fila.

    Raises:
        sqlite3.Error: Si la eliminación falla.
    """

    return _delete_row("chat_sessions", session_id)


def create_chat_message(session_id: str, role: str, content: str) -> sqlite3.Row:
    """Crea y devuelve un mensaje de chat.

    Args:
        session_id: Identificador de la sesión propietaria.
        role: Rol del emisor del mensaje.
        content: Contenido textual del mensaje.

    Returns:
        La fila del mensaje creado.

    Raises:
        sqlite3.Error: Si la inserción falla.
        RuntimeError: Si SQLite no informa el identificador creado.
    """

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO chat_messages (session_id, role, content)
            VALUES (?, ?, ?)
            """,
            (session_id, role, content),
        )
        identifier = _inserted_id(cursor.lastrowid)
    return get_chat_message(identifier)


def get_chat_message(message_id: int) -> sqlite3.Row:
    """Obtiene un mensaje por su identificador.

    Args:
        message_id: Identificador del mensaje.

    Returns:
        La fila del mensaje encontrado.

    Raises:
        LookupError: Si no existe el mensaje solicitado.
        sqlite3.Error: Si la consulta falla.
    """

    row = _get_row("chat_messages", message_id)
    if row is None:
        raise LookupError(f"No existe el mensaje {message_id}.")
    return row


def list_chat_messages(session_id: str) -> list[sqlite3.Row]:
    """Lista cronológicamente los mensajes de una sesión.

    Args:
        session_id: Identificador de la sesión.

    Returns:
        Lista de mensajes pertenecientes a la sesión.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        return list(
            connection.execute(
                "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id",
                (session_id,),
            )
        )


def update_chat_message(message_id: int, **fields: Any) -> sqlite3.Row:
    """Actualiza el rol o contenido de un mensaje.

    Args:
        message_id: Identificador del mensaje.
        **fields: Valores de ``role`` o ``content``.

    Returns:
        La fila actualizada del mensaje.

    Raises:
        LookupError: Si el mensaje no existe.
        ValueError: Si no hay campos o alguno no es editable.
        sqlite3.Error: Si la actualización falla.
    """

    _update_row("chat_messages", message_id, fields, {"role", "content"})
    return get_chat_message(message_id)


def delete_chat_message(message_id: int) -> bool:
    """Elimina un mensaje por su identificador.

    Args:
        message_id: Identificador del mensaje.

    Returns:
        ``True`` cuando se eliminó una fila.

    Raises:
        sqlite3.Error: Si la eliminación falla.
    """

    return _delete_row("chat_messages", message_id)


def create_agent_trace(
    session_id: str,
    message_id: int | None,
    agent_name: str,
    iteration: int,
    source_type: str,
    payload_json: str,
    duration_ms: int,
) -> sqlite3.Row:
    """Crea y devuelve una traza de ejecución de agente.

    Args:
        session_id: Identificador de la sesión asociada.
        message_id: Identificador opcional del mensaje asociado.
        agent_name: Nombre del agente que produjo la traza.
        iteration: Número de iteración del flujo.
        source_type: Origen de la evidencia o decisión.
        payload_json: Contenido serializado de la traza.
        duration_ms: Duración de ejecución en milisegundos.

    Returns:
        La fila de la traza creada.

    Raises:
        sqlite3.Error: Si la inserción falla.
        RuntimeError: Si SQLite no informa el identificador creado.
    """

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO agent_traces (
                session_id, message_id, agent_name, iteration, source_type,
                payload_json, duration_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                message_id,
                agent_name,
                iteration,
                source_type,
                payload_json,
                duration_ms,
            ),
        )
        identifier = _inserted_id(cursor.lastrowid)
    return get_agent_trace(identifier)


def get_agent_trace(trace_id: int) -> sqlite3.Row:
    """Obtiene una traza por su identificador.

    Args:
        trace_id: Identificador de la traza.

    Returns:
        La fila de la traza encontrada.

    Raises:
        LookupError: Si no existe la traza solicitada.
        sqlite3.Error: Si la consulta falla.
    """

    row = _get_row("agent_traces", trace_id)
    if row is None:
        raise LookupError(f"No existe la traza {trace_id}.")
    return row


def list_agent_traces(session_id: str | None = None) -> list[sqlite3.Row]:
    """Lista trazas de agentes, opcionalmente filtradas por sesión.

    Args:
        session_id: Identificador opcional de la sesión.

    Returns:
        Lista de trazas ordenadas por creación.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    query = "SELECT * FROM agent_traces"
    parameters: tuple[Any, ...] = ()
    if session_id is not None:
        query += " WHERE session_id = ?"
        parameters = (session_id,)
    query += " ORDER BY id"
    with _connect() as connection:
        return list(connection.execute(query, parameters))


def list_generated_repositories() -> list[sqlite3.Row]:
    """Lista los repositorios generados desde el más reciente.

    Returns:
        Lista de filas de repositorios registrados.

    Raises:
        sqlite3.Error: Si la consulta falla.
    """

    with _connect() as connection:
        return list(
            connection.execute(
                "SELECT * FROM generated_repositories ORDER BY id DESC"
            )
        )


def create_generated_repository(
    session_id: str | None,
    repo_name: str,
    topology: str,
    technologies: list[str],
    excluded_optionals: list[str],
    local_path: str,
    github_url: str | None,
    status: str,
) -> sqlite3.Row:
    """Registra y devuelve un repositorio generado.

    Args:
        session_id: Identificador opcional de la sesión de origen.
        repo_name: Nombre normalizado del repositorio.
        topology: Topología elegida para la propuesta.
        technologies: Tecnologías incluidas en el scaffolding.
        excluded_optionals: Capacidades opcionales descartadas.
        local_path: Ruta absoluta del repositorio en disco.
        github_url: URL pública del repositorio, si fue publicado.
        status: Estado final de generación o publicación.

    Returns:
        La fila insertada del repositorio generado.

    Raises:
        sqlite3.Error: Si la inserción falla.
        RuntimeError: Si SQLite no informa el identificador creado.
    """

    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO generated_repositories (
                session_id,
                repo_name,
                topology,
                technologies_json,
                excluded_optionals_json,
                local_path,
                github_url,
                status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                repo_name,
                topology,
                json.dumps(technologies, ensure_ascii=False),
                json.dumps(excluded_optionals, ensure_ascii=False),
                local_path,
                github_url,
                status,
            ),
        )
        identifier = _inserted_id(cursor.lastrowid)
    row = _get_row("generated_repositories", identifier)
    if row is None:
        raise RuntimeError("No fue posible recuperar el repositorio generado.")
    return row


def update_agent_trace(trace_id: int, **fields: Any) -> sqlite3.Row:
    """Actualiza campos permitidos de una traza.

    Args:
        trace_id: Identificador de la traza.
        **fields: Valores de ``session_id``, ``message_id``, ``agent_name``,
            ``iteration``, ``source_type``, ``payload_json`` o ``duration_ms``.

    Returns:
        La fila actualizada de la traza.

    Raises:
        LookupError: Si la traza no existe.
        ValueError: Si no hay campos o alguno no es editable.
        sqlite3.Error: Si la actualización falla.
    """

    _update_row(
        "agent_traces",
        trace_id,
        fields,
        {
            "session_id",
            "message_id",
            "agent_name",
            "iteration",
            "source_type",
            "payload_json",
            "duration_ms",
        },
    )
    return get_agent_trace(trace_id)


def delete_agent_trace(trace_id: int) -> bool:
    """Elimina una traza por su identificador.

    Args:
        trace_id: Identificador de la traza.

    Returns:
        ``True`` cuando se eliminó una fila.

    Raises:
        sqlite3.Error: Si la eliminación falla.
    """

    return _delete_row("agent_traces", trace_id)


def _get_row(table: str, identifier: int | str) -> sqlite3.Row | None:
    with _connect() as connection:
        return connection.execute(
            f"SELECT * FROM {table} WHERE id = ?", (identifier,)
        ).fetchone()


def _update_row(
    table: str,
    identifier: int | str,
    fields: dict[str, Any],
    allowed_fields: set[str],
    extra_assignments: list[str] | None = None,
) -> None:
    if not fields:
        raise ValueError("Debe proporcionar al menos un campo para actualizar.")
    unknown_fields = set(fields) - allowed_fields
    if unknown_fields:
        raise ValueError(
            "Campos no editables: " + ", ".join(sorted(unknown_fields))
        )
    assignments = [f"{field} = ?" for field in fields]
    assignments.extend(extra_assignments or [])
    with _connect() as connection:
        cursor = connection.execute(
            f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?",
            (*fields.values(), identifier),
        )
        if cursor.rowcount == 0:
            raise LookupError(f"No existe el registro {identifier} en {table}.")


def _delete_row(table: str, identifier: int | str) -> bool:
    with _connect() as connection:
        cursor = connection.execute(
            f"DELETE FROM {table} WHERE id = ?", (identifier,)
        )
        return cursor.rowcount > 0
