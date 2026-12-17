"""Orquesta los agentes de arquitectura y persiste su trazabilidad."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from backend.app.agents.llm_client import LLMClient
from backend.app.agents.memory import ConversationMemory
from backend.app.config import (
    APPROVED_TECHNOLOGIES,
    UNAPPROVED_TECH_MESSAGE,
    get_settings,
)
from backend.app.db import (
    create_agent_trace,
    create_chat_message,
    get_chat_session,
    update_chat_session,
)
from backend.app.rag.retriever import retrieve


class OrchestrationError(RuntimeError):
    """Indica un fallo controlado durante la ejecución del flujo multiagente.

    Args:
        message: Descripción legible del fallo.

    Returns:
        Una excepción lista para indicar un fallo del flujo.

    Raises:
        TypeError: Si ``message`` no es una cadena.
    """


def _prompt_path(filename: str) -> Path:
    """Resuelve un prompt ubicado en backend/prompts."""

    return get_settings().project_root / "backend" / "prompts" / filename


def _read_prompt(filename: str) -> str:
    """Lee un prompt en UTF-8."""

    path = _prompt_path(filename)
    if not path.is_file():
        raise OrchestrationError(f"No existe el prompt requerido: {path.name}.")
    return path.read_text(encoding="utf-8")


def parse_optional_ids(content: str | None = None) -> list[str]:
    """Extrae los identificadores de capacidades opcionales de su prompt.

    Args:
        content: Contenido opcional; si se omite se lee ``opcionales.md``.

    Returns:
        Identificadores en el orden definido por el catálogo.

    Raises:
        OrchestrationError: Si el prompt obligatorio no existe.
    """

    source = _read_prompt("opcionales.md") if content is None else content
    identifiers: list[str] = []
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("- `") and "`:" in stripped:
            identifiers.append(stripped.split("`", 2)[1])
    return identifiers


def _json_prompt(payload: dict[str, Any]) -> str:
    """Serializa un payload para enviarlo a un agente."""

    return json.dumps(payload, ensure_ascii=False, indent=2)


def _event(
    step: str,
    status: str,
    payload: dict[str, Any],
    iteration: int = 0,
) -> dict[str, Any]:
    """Construye un evento SSE estructurado."""

    return {
        "event": "agent_event",
        "step": step,
        "status": status,
        "iteration": iteration,
        "payload": payload,
    }


def _persist_trace(
    session_id: str,
    message_id: int,
    agent_name: str,
    iteration: int,
    source_type: str,
    payload: dict[str, Any],
    started_at: float,
) -> None:
    """Persiste el resultado detallado de un agente."""

    create_agent_trace(
        session_id=session_id,
        message_id=message_id,
        agent_name=agent_name,
        iteration=iteration,
        source_type=source_type,
        payload_json=_json_prompt(payload),
        duration_ms=int((time.perf_counter() - started_at) * 1000),
    )


def _normalize_proposal(
    proposal: dict[str, Any],
    requested_technologies: list[Any],
    retained_optionals: list[str],
    excluded_optionals: list[str],
) -> dict[str, Any]:
    """Aplica invariantes obligatorios a la propuesta generada."""

    normalized = dict(proposal)
    technologies = [
        technology
        for technology in requested_technologies
        if str(technology) in APPROVED_TECHNOLOGIES
    ]
    normalized["tecnologias"] = technologies
    if normalized.get("respuesta_usuario") == UNAPPROVED_TECH_MESSAGE:
        normalized["respuesta_usuario"] = (
            "Se propone el siguiente scaffolding sin lógica de negocio, "
            "alineado con la solicitud y las reglas obligatorias."
        )
    optional_values = normalized.get("opcionales_incluidas", [])
    if not isinstance(optional_values, list):
        optional_values = []
    normalized["opcionales_incluidas"] = [
        option
        for option in retained_optionals
        if option in optional_values or not optional_values
    ]
    markers = {
        "docker": ("dockerfile", "docker-compose"),
        "ci_cd": (".github/workflows",),
        "linter_formatter": ("ruff", "eslint", "prettier", "checkstyle"),
        "testing": ("test", "pytest", "vitest", "jest", "junit"),
        "openapi": ("openapi", "swagger"),
    }
    tree_values = normalized.get("arbol_archivos", [])
    tree = (
        [str(value) for value in tree_values] if isinstance(tree_values, list) else []
    )
    tree = [
        path
        for path in tree
        if not any(
            marker in path.lower()
            for option in excluded_optionals
            for marker in markers.get(option, ())
        )
    ]
    for required_path in (
        "README.md",
        ".gitignore",
        ".env.example",
        "metadatos-service-catalog.yaml",
    ):
        if not any(
            Path(path).name.lower() == required_path.lower() for path in tree
        ):
            tree.append(required_path)
    normalized["arbol_archivos"] = tree
    if normalized.get("topologia") not in {"monorepo", "multirepo"}:
        normalized["topologia"] = "monorepo"
    if not str(normalized.get("justificacion_topologia", "")).strip():
        normalized["justificacion_topologia"] = (
            "Monorepo seleccionado para coordinar componentes y cambios "
            "transversales en una única unidad de versionado."
        )
    repository_name = str(normalized.get("nombre_repositorio", "")).strip()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", repository_name):
        normalized["nombre_repositorio"] = "arquitectura-propuesta"
    catalog = normalized.get("metadatos_service_catalog")
    normalized["metadatos_service_catalog"] = (
        dict(catalog) if isinstance(catalog, dict) else {}
    )
    return normalized


class AgentOrchestrator:
    """Ejecuta análisis, recuperación, generación y evaluación secuenciales.

    Args:
        llm_client: Cliente opcional para inyectar otra implementación.
        memory: Gestor opcional de memoria conversacional.

    Returns:
        Una instancia lista para ejecutar el flujo multiagente.

    Raises:
        ValueError: Si una dependencia suministrada es inválida.
    """

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        memory: ConversationMemory | None = None,
    ) -> None:
        """Inicializa dependencias compartidas del flujo.

        Args:
            llm_client: Cliente opcional para inyectar otra implementación.
            memory: Gestor opcional de memoria conversacional.

        Returns:
            Ninguno.

        Raises:
            ValueError: Si una dependencia suministrada es inválida.
        """

        self._llm = llm_client or LLMClient()
        self._memory = memory or ConversationMemory()

    def run(
        self,
        session_id: str,
        message: str,
        excluded_optionals: list[str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Procesa un mensaje y produce eventos en vivo hasta el resultado final.

        Args:
            session_id: Sesión de chat que recibe el mensaje.
            message: Solicitud actual del usuario.
            excluded_optionals: Identificadores opcionales descartados.

        Returns:
            Iterador de eventos del flujo con un evento final ``done``.

        Raises:
            LookupError: Si la sesión no existe.
            ValueError: Si el mensaje está vacío o hay opcionales desconocidos.
            OrchestrationError: Si falta algún prompt requerido.
            LLMResponseError: Si uno de los agentes no devuelve JSON válido.
            Exception: Si falla una dependencia externa o la persistencia.
        """

        get_chat_session(session_id)
        normalized_message = message.strip()
        if not normalized_message:
            raise ValueError("El mensaje no puede estar vacío.")
        optional_catalog = parse_optional_ids()
        exclusions = list(dict.fromkeys(excluded_optionals or []))
        unknown = sorted(set(exclusions) - set(optional_catalog))
        if unknown:
            raise ValueError(
                "Opcionales desconocidos: " + ", ".join(unknown)
            )
        user_message = create_chat_message(session_id, "user", normalized_message)
        user_message_id = int(user_message["id"])
        active_memory = self._memory.get_summary(session_id)
        mandatory = _read_prompt("obligatorias.md")
        optional = _read_prompt("opcionales.md")

        yield _event("analizador", "started", {"message": normalized_message})
        started_at = time.perf_counter()
        analysis = self._llm.invoke_json(
            _read_prompt("01_analizador.md"),
            _json_prompt(
                {
                    "solicitud_actual": normalized_message,
                    "memoria_activa": active_memory,
                    "reglas_obligatorias": mandatory,
                }
            ),
        )
        _persist_trace(
            session_id,
            user_message_id,
            "analizador",
            0,
            "analysis",
            analysis,
            started_at,
        )
        yield _event("analizador", "completed", analysis)

        requested_technologies = analysis.get("tecnologias_solicitadas", [])
        if not isinstance(requested_technologies, list):
            requested_technologies = []
        policy_rejected = (
            not bool(analysis.get("tecnologia_aprobada", True))
            or any(
                str(technology) not in APPROVED_TECHNOLOGIES
                for technology in requested_technologies
            )
        )
        if policy_rejected:
            yield from self._finish(
                session_id=session_id,
                proposal={
                    "respuesta_usuario": UNAPPROVED_TECH_MESSAGE,
                    "topologia": "",
                    "justificacion_topologia": "",
                    "nombre_repositorio": "",
                    "tecnologias": [],
                    "opcionales_incluidas": [],
                    "arbol_archivos": [],
                    "metadatos_service_catalog": {},
                },
                source_type="policy",
            )
            return
        if bool(analysis.get("requiere_aclaracion", False)):
            questions = analysis.get("preguntas_faltantes", [])
            response = "Necesito aclarar lo siguiente:\n" + "\n".join(
                f"- {question}" for question in questions
            )
            yield from self._finish(
                session_id=session_id,
                proposal={
                    "respuesta_usuario": response,
                    "requiere_aclaracion": True,
                    "preguntas_faltantes": questions,
                },
                source_type="clarification",
            )
            return

        retrieval_query = str(analysis.get("consulta_rag_en", "")).strip()
        yield _event("recuperador", "started", {"query": retrieval_query})
        started_at = time.perf_counter()
        retrieval = retrieve(retrieval_query)
        chunks_for_agent = (
            retrieval["chunks"] if retrieval["source_type"] == "rag" else []
        )
        retrieval_event = {
            **retrieval,
            "selected_chunks": chunks_for_agent,
        }
        yield _event("recuperador", "retrieval_completed", retrieval_event, 0)
        evidence = self._llm.invoke_json(
            _read_prompt("02_recuperador.md"),
            _json_prompt(
                {
                    "consulta_rag_en": retrieval_query,
                    "source_type": retrieval["source_type"],
                    "fragmentos": chunks_for_agent,
                }
            ),
        )
        _persist_trace(
            session_id,
            user_message_id,
            "recuperador",
            0,
            str(retrieval["source_type"]),
            {"retrieval": retrieval_event, "synthesis": evidence},
            started_at,
        )
        yield _event("recuperador", "completed", evidence, 0)

        settings = get_settings()
        corrections: list[Any] = []
        final_proposal: dict[str, Any] = {}
        final_evaluation: dict[str, Any] = {}
        retained_optionals = [
            option for option in optional_catalog if option not in exclusions
        ]
        for iteration in range(1, settings.max_evaluator_iterations + 1):
            yield _event(
                "generador",
                "started",
                {"attempt": iteration, "corrections": corrections},
                iteration,
            )
            started_at = time.perf_counter()
            proposal = self._llm.invoke_json(
                _read_prompt("03_generador.md")
                + (
                    "\n\nINVARIANTE ADICIONAL: el agente analizador aprobó "
                    "las tecnologías. No devuelvas el mensaje de rechazo. "
                    "Usa únicamente las tecnologías recibidas; no agregues otras."
                ),
                _json_prompt(
                    {
                        "necesidad_analizada": analysis.get(
                            "necesidad_analizada", ""
                        ),
                        "tecnologias_solicitadas": analysis.get(
                            "tecnologias_solicitadas", []
                        ),
                        "evidencia": evidence,
                        "reglas_obligatorias": mandatory,
                        "capacidades_opcionales": optional,
                        "opcionales_descartadas": exclusions,
                        "opcionales_permitidas": retained_optionals,
                        "memoria_activa": active_memory,
                        "correcciones": corrections,
                    }
                ),
            )
            proposal = _normalize_proposal(
                proposal,
                requested_technologies,
                retained_optionals,
                exclusions,
            )
            _persist_trace(
                session_id,
                user_message_id,
                "generador",
                iteration,
                str(retrieval["source_type"]),
                proposal,
                started_at,
            )
            yield _event("generador", "completed", proposal, iteration)

            yield _event("evaluador", "started", {"attempt": iteration}, iteration)
            started_at = time.perf_counter()
            evaluation = self._llm.invoke_json(
                _read_prompt("04_evaluador.md")
                + (
                    "\n\nINVARIANTE ADICIONAL: evalúa literalmente los campos "
                    "tecnologias y arbol_archivos recibidos. No atribuyas "
                    "tecnologías ni archivos que no estén presentes."
                ),
                _json_prompt(
                    {
                        "propuesta": proposal,
                        "reglas_obligatorias": mandatory,
                        "tecnologias_aprobadas": list(APPROVED_TECHNOLOGIES),
                        "opcionales_descartadas": exclusions,
                        "evidencia": evidence,
                    }
                ),
            )
            _persist_trace(
                session_id,
                user_message_id,
                "evaluador",
                iteration,
                str(retrieval["source_type"]),
                evaluation,
                started_at,
            )
            yield _event("evaluador", "completed", evaluation, iteration)
            final_proposal = proposal
            final_evaluation = evaluation
            if bool(evaluation.get("aprobado", False)):
                break
            corrections = evaluation.get("correcciones", [])
        final_payload = {
            **final_proposal,
            "evaluacion": final_evaluation,
            "source_type": retrieval["source_type"],
            "excluded_optionals": exclusions,
        }
        yield from self._finish(
            session_id=session_id,
            proposal=final_payload,
            source_type=str(retrieval["source_type"]),
        )

    def _finish(
        self,
        session_id: str,
        proposal: dict[str, Any],
        source_type: str,
    ) -> Iterator[dict[str, Any]]:
        """Persiste la propuesta final, mensaje y memoria de una ejecución."""

        serialized = _json_prompt(proposal)
        create_chat_message(session_id, "assistant", serialized)
        memory_summary = self._memory.update_after_response(
            session_id, str(proposal.get("respuesta_usuario", serialized))
        )
        update_chat_session(
            session_id,
            last_proposal_json=serialized,
            memory_summary=memory_summary,
        )
        yield {
            "event": "done",
            "source_type": source_type,
            "proposal": proposal,
            "memory_summary": memory_summary,
        }


def update_active_optionals(
    session_id: str, excluded_optionals: list[str]
) -> dict[str, Any]:
    """Actualiza capacidades opcionales de la propuesta activa.

    Args:
        session_id: Sesión cuya propuesta debe modificarse.
        excluded_optionals: Identificadores que deben eliminarse.

    Returns:
        Propuesta estructurada actualizada y persistida.

    Raises:
        LookupError: Si la sesión o una propuesta activa no existen.
        ValueError: Si se proporcionan identificadores opcionales desconocidos.
        OrchestrationError: Si falta ``opcionales.md``.
        json.JSONDecodeError: Si la propuesta persistida está corrupta.
        sqlite3.Error: Si SQLite no puede persistir el cambio.
    """

    session = get_chat_session(session_id)
    serialized = session["last_proposal_json"]
    if not serialized:
        raise LookupError("La sesión no tiene una propuesta activa.")
    catalog = parse_optional_ids()
    exclusions = list(dict.fromkeys(excluded_optionals))
    unknown = sorted(set(exclusions) - set(catalog))
    if unknown:
        raise ValueError("Opcionales desconocidos: " + ", ".join(unknown))
    proposal = json.loads(str(serialized))
    included = [
        option
        for option in proposal.get("opcionales_incluidas", catalog)
        if option not in exclusions
    ]
    proposal["opcionales_incluidas"] = included
    proposal["excluded_optionals"] = exclusions
    markers = {
        "docker": ("dockerfile", "docker-compose"),
        "ci_cd": (".github/workflows",),
        "linter_formatter": ("ruff", "eslint", "prettier", "checkstyle"),
        "testing": ("test", "pytest", "vitest", "jest", "junit"),
        "openapi": ("openapi", "swagger"),
    }
    tree = proposal.get("arbol_archivos", [])
    if isinstance(tree, list):
        proposal["arbol_archivos"] = [
            path
            for path in tree
            if not any(
                marker in str(path).lower()
                for option in exclusions
                for marker in markers.get(option, ())
            )
        ]
    updated = _json_prompt(proposal)
    update_chat_session(session_id, last_proposal_json=updated)
    return proposal
