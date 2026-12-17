"""Orquesta los agentes de arquitectura y persiste su trazabilidad."""

from __future__ import annotations

import json
import re
import time
import unicodedata
from collections.abc import Iterator
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from backend.app.agents.llm_client import LLMClient
from backend.app.agents.memory import ConversationMemory
from backend.app.config import (
    APPROVED_LIFECYCLES,
    APPROVED_TECHNOLOGIES,
    UNAPPROVED_TECH_MESSAGE,
    get_settings,
)
from backend.app.db import (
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


def validate_backstage_requirements(
    datos_backstage: dict[str, Any], user_message: str = ""
) -> list[str]:
    """Valida los datos obligatorios para registrar un repositorio en Backstage.

    Args:
        datos_backstage: Datos extraídos explícitamente por el agente analizador.
        user_message: Mensaje original del usuario para detectar valores no
            aprobados de ciclo de vida.

    Returns:
        Preguntas de aclaración en el orden requerido, sin asumir valores.

    Raises:
        TypeError: Si ``datos_backstage`` no es un diccionario.
    """

    if not isinstance(datos_backstage, dict):
        raise TypeError("datos_backstage debe ser un diccionario.")
    generic_values = {"", "unknown", "n/a", "tbd", "pendiente"}
    questions: list[str] = []
    owner_value = datos_backstage.get("owner")
    lifecycle_value = datos_backstage.get("lifecycle")
    system_value = datos_backstage.get("system")
    description_value = datos_backstage.get("description")
    owner = owner_value.strip().lower() if isinstance(owner_value, str) else ""
    lifecycle = (
        lifecycle_value.strip().lower()
        if isinstance(lifecycle_value, str)
        else ""
    )
    system = system_value.strip().lower() if isinstance(system_value, str) else ""
    description = (
        description_value.strip() if isinstance(description_value, str) else ""
    )
    unsupported_lifecycle: str | None = None
    unsupported_values = (
        "experimental",
        "deprecated",
        "staging",
        "beta",
        "alpha",
        "dev",
        "prod",
        "qa",
    )
    if isinstance(user_message, str):
        normalized_message = unicodedata.normalize(
            "NFKD", user_message.lower()
        )
        normalized_message = "".join(
            character
            for character in normalized_message
            if not unicodedata.combining(character)
        )
        for value in unsupported_values:
            if re.search(rf"\b{re.escape(value)}\b", normalized_message):
                unsupported_lifecycle = value
                break
    if unsupported_lifecycle is None and lifecycle not in APPROVED_LIFECYCLES:
        lifecycle_candidate = (
            lifecycle_value.strip().lower()
            if isinstance(lifecycle_value, str)
            else ""
        )
        if lifecycle_candidate in unsupported_values:
            unsupported_lifecycle = lifecycle_candidate
    if owner in generic_values:
        questions.append(
            "¿Qué equipo o propietario (owner) será responsable del repositorio "
            "en Backstage?"
        )
    if lifecycle not in APPROVED_LIFECYCLES or unsupported_lifecycle is not None:
        if unsupported_lifecycle:
            questions.append(
                f"El ciclo de vida '{unsupported_lifecycle}' no está aprobado. "
                "Indica cuál de los ciclos de vida aprobados deseas usar: "
                "developing, test o production."
            )
        else:
            questions.append(
                "¿Cuál es el ciclo de vida (lifecycle) del repositorio? Solo se "
                "aprueban: developing, test o production."
            )
    if system in generic_values:
        questions.append(
            "¿A qué sistema o dominio de Backstage (system) pertenece este "
            "repositorio?"
        )
    if not description:
        questions.append(
            "¿Cuál es la descripción breve del propósito del repositorio para "
            "el catálogo de Backstage?"
        )
    return questions


def filter_redundant_backstage_questions(llm_questions: list[str]) -> list[str]:
    """Filtra preguntas del LLM redundantes con los requisitos de Backstage.

    Args:
        llm_questions: Preguntas de aclaración propuestas por el agente analizador.

    Returns:
        Preguntas técnicas que no mencionan los cuatro campos oficiales de
        Backstage, conservando su orden original.

    Raises:
        TypeError: Si ``llm_questions`` no es una lista de cadenas.
    """

    if not isinstance(llm_questions, list) or any(
        not isinstance(question, str) for question in llm_questions
    ):
        raise TypeError("llm_questions debe ser una lista de cadenas.")
    markers = (
        "owner",
        "propietario",
        "equipo responsable",
        "lifecycle",
        "ciclo de vida",
        "developing",
        "system",
        "sistema",
        "dominio",
        "descripcion",
        "backstage",
        "catalogo",
    )
    filtered: list[str] = []
    seen: set[str] = set()
    for question in llm_questions:
        normalized = unicodedata.normalize("NFKD", question.strip().lower())
        normalized = "".join(
            character for character in normalized if not unicodedata.combining(character)
        )
        if any(marker in normalized for marker in markers):
            continue
        deduplication_key = " ".join(normalized.split())
        if deduplication_key and deduplication_key not in seen:
            filtered.append(question.strip())
            seen.add(deduplication_key)
    return filtered


def _json_prompt(payload: dict[str, Any]) -> str:
    """Serializa un payload para enviarlo a un agente."""

    return json.dumps(payload, ensure_ascii=False, indent=2)


def normalize_approved_technology(value: Any) -> str | None:
    """Normaliza alias y errores tipográficos a una tecnología aprobada.

    Args:
        value: Tecnología detectada por el analizador.

    Returns:
        Etiqueta canónica aprobada o ``None`` cuando no puede mapearse con
        suficiente certeza.

    Raises:
        TypeError: Si ``value`` no puede convertirse de forma segura en texto.
    """

    text = unicodedata.normalize("NFKD", str(value).strip().lower())
    text = "".join(
        character for character in text if not unicodedata.combining(character)
    )
    compact = re.sub(r"[^a-z0-9]+", "", text)
    aliases = {
        "Python/FastAPI": (
            "python",
            "pythonfastapi",
            "fastapi",
            "py",
            "phyton",
            "pyhton",
            "pythonfast",
        ),
        "Node/TypeScript": (
            "node",
            "nodejs",
            "nodejavascript",
            "typescript",
            "ts",
            "nodetypescript",
        ),
        "Java/Spring Boot": (
            "java",
            "spring",
            "springboot",
            "javaspringboot",
        ),
        "React/Vite/HeroUI v3/Tailwind v4": (
            "react",
            "vite",
            "reactvite",
            "heroui",
            "herouiv3",
            "tailwind",
            "tailwindv4",
            "reactviteherouiv3tailwindv4",
        ),
        "Angular con SSR": (
            "angular",
            "angularssr",
            "angularconssr",
        ),
    }
    if compact in set().union(*map(set, aliases.values())):
        for canonical, values in aliases.items():
            if compact in values:
                return canonical
    candidates = [
        (SequenceMatcher(None, compact, alias).ratio(), canonical)
        for canonical, values in aliases.items()
        for alias in values
        if len(compact) >= 4 and len(alias) >= 4
    ]
    if candidates:
        score, canonical = max(candidates)
        if score >= 0.82:
            return canonical
    return None


def extract_approved_technologies(user_message: str) -> list[str]:
    """Extrae tecnologías aprobadas directamente del mensaje actual.

    Args:
        user_message: Solicitud original del usuario.

    Returns:
        Etiquetas canónicas detectadas mediante alias y similitud tipográfica.

    Raises:
        TypeError: Si ``user_message`` no es una cadena.
    """

    if not isinstance(user_message, str):
        raise TypeError("user_message debe ser una cadena.")
    normalized_message = unicodedata.normalize("NFKD", user_message.lower())
    normalized_message = "".join(
        character
        for character in normalized_message
        if not unicodedata.combining(character)
    )
    technologies: list[str] = []
    for token in re.findall(r"[a-z0-9]+", normalized_message):
        technology = normalize_approved_technology(token)
        if technology is not None and technology not in technologies:
            technologies.append(technology)
    return technologies


def _technology_is_mentioned(value: str, user_message: str) -> bool:
    normalized_message = unicodedata.normalize("NFKD", user_message.lower())
    normalized_message = "".join(
        character
        for character in normalized_message
        if not unicodedata.combining(character)
    )
    normalized_value = unicodedata.normalize("NFKD", value.lower())
    normalized_value = "".join(
        character
        for character in normalized_value
        if not unicodedata.combining(character)
    )
    meaningful_parts = [
        part
        for part in re.findall(r"[a-z0-9]+", normalized_value)
        if len(part) >= 3
    ]
    return any(
        re.search(rf"\b{re.escape(part)}\b", normalized_message)
        for part in meaningful_parts
    )


def _normalize_requested_technologies(values: list[Any]) -> tuple[list[str], list[str]]:
    normalized: list[str] = []
    rejected: list[str] = []
    for value in values:
        canonical = normalize_approved_technology(value)
        if canonical is None:
            rejected.append(str(value))
        elif canonical not in normalized:
            normalized.append(canonical)
    return normalized, rejected


def _policy_rejection_message(
    analysis: dict[str, Any], requested_technologies: list[Any]
) -> str:
    message = str(analysis.get("mensaje_rechazo") or "").strip()
    if message and message != UNAPPROVED_TECH_MESSAGE:
        return message
    rejected = next(
        (
            str(technology)
            for technology in requested_technologies
            if str(technology) not in APPROVED_TECHNOLOGIES
        ),
        "La tecnología solicitada",
    )
    return (
        f"La tecnología {rejected} no está aprobada según las reglas de "
        "arquitectura de la compañía.\n\n"
        "Backend:\n"
        "- Python/FastAPI\n"
        "- Node/TypeScript\n"
        "- Java/Spring Boot\n\n"
        "Frontend:\n"
        "- React/Vite/HeroUI v3/Tailwind v4\n"
        "- Angular con SSR\n\n"
        "Elige una opción de la lista para continuar con el scaffolding."
    )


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


def _normalize_proposal(
    proposal: dict[str, Any],
    requested_technologies: list[Any],
    retained_optionals: list[str],
    excluded_optionals: list[str],
    datos_backstage: dict[str, Any],
) -> dict[str, Any]:
    """Aplica invariantes obligatorios a la propuesta generada."""

    normalized = dict(proposal)
    technologies = [
        technology
        for technology in requested_technologies
        if str(technology) in APPROVED_TECHNOLOGIES
    ]
    normalized["tecnologias"] = technologies
    response = str(normalized.get("respuesta_usuario") or "").strip()
    if response == UNAPPROVED_TECH_MESSAGE:
        normalized["respuesta_usuario"] = (
            "Se propone el siguiente scaffolding sin lógica de negocio, "
            "alineado con la solicitud y las reglas obligatorias."
        )
    elif not response:
        topology = str(normalized.get("topologia") or "topología propuesta")
        repository_name = str(
            normalized.get("nombre_repositorio") or "repositorio propuesto"
        )
        technology_summary = (
            ", ".join(technologies)
            if technologies
            else "la tecnología aprobada"
        )
        normalized["respuesta_usuario"] = (
            f"Se propone el repositorio {repository_name} con topología "
            f"{topology} y la pila {technology_summary}. La estructura "
            "generada cumple las reglas obligatorias e incluye el manifiesto "
            "de Backstage Software Catalog sin lógica de negocio."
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
    for field in ("owner", "lifecycle", "system", "description"):
        normalized["metadatos_service_catalog"][field] = datos_backstage[field]
    if "type" in datos_backstage:
        normalized["metadatos_service_catalog"]["type"] = datos_backstage["type"]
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
        create_chat_message(session_id, "user", normalized_message)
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
        model_analysis = dict(analysis)
        analyzer_duration_ms = int((time.perf_counter() - started_at) * 1000)
        requested_values = analysis.get("tecnologias_solicitadas", [])
        if not isinstance(requested_values, list):
            requested_values = []
        requested_technologies, unrecognized_technologies = (
            _normalize_requested_technologies(requested_values)
        )
        message_technologies = extract_approved_technologies(normalized_message)
        for technology in message_technologies:
            if technology not in requested_technologies:
                requested_technologies.append(technology)
        unrecognized_technologies = [
            technology
            for technology in unrecognized_technologies
            if _technology_is_mentioned(technology, normalized_message)
        ]
        analysis["tecnologias_solicitadas"] = requested_technologies
        policy_rejected = (
            bool(unrecognized_technologies)
            or (
                not bool(analysis.get("tecnologia_aprobada", True))
                and not requested_technologies
            )
        )
        datos_backstage_value = analysis.get("datos_backstage")
        datos_backstage = (
            dict(datos_backstage_value)
            if isinstance(datos_backstage_value, dict)
            else {}
        )
        backstage_questions = (
            []
            if policy_rejected
            else validate_backstage_requirements(datos_backstage, normalized_message)
        )
        analyst_questions_value = analysis.get("preguntas_faltantes", [])
        analyst_questions = (
            analyst_questions_value
            if isinstance(analyst_questions_value, list)
            and all(isinstance(question, str) for question in analyst_questions_value)
            else []
        )
        technical_questions = filter_redundant_backstage_questions(
            analyst_questions
        )
        combined_questions = list(
            dict.fromkeys(
                str(question)
                for question in [*backstage_questions, *technical_questions]
                if str(question).strip()
            )
        )
        if not policy_rejected:
            analysis["requiere_aclaracion"] = bool(combined_questions)
            analysis["preguntas_faltantes"] = combined_questions
        yield _event(
            "analizador",
            "completed",
            {
                "proceso": (
                    f"Se evaluó la solicitud del usuario: {normalized_message}. "
                    f"Memoria previa {'utilizada' if active_memory.strip() else 'no utilizada'}."
                ),
                "analisis": {
                    "tecnologias_solicitadas": requested_technologies,
                    "aprobado": not policy_rejected,
                    "datos_backstage": datos_backstage,
                    "consulta_rag_en": analysis.get("consulta_rag_en", ""),
                    "preguntas_faltantes": combined_questions,
                    "rechazo": policy_rejected,
                },
                "respuesta_modelo": model_analysis,
                "duration_ms": analyzer_duration_ms,
            },
        )
        if policy_rejected:
            yield from self._finish(
                session_id=session_id,
                proposal={
                    "respuesta_usuario": _policy_rejection_message(
                        analysis, unrecognized_technologies
                    ),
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
            questions = combined_questions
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
        retrieval_duration_ms = int((time.perf_counter() - started_at) * 1000)
        chunks_recuperados = [
            {
                "source_file": str(chunk.get("filename", "")),
                "page": int(chunk.get("page", 0)),
                "similarity": float(chunk.get("score", 0.0)),
                "chunk_id": str(chunk.get("chunk_id", "")),
                "text": str(chunk.get("text", chunk.get("text_preview", ""))),
            }
            for chunk in retrieval.get("chunks", [])
            if isinstance(chunk, dict)
        ]
        yield _event(
            "recuperador",
            "completed",
            {
                "proceso": {
                    "consulta_rag_en": retrieval_query,
                    "candidatos": len(chunks_recuperados),
                    "umbral_similitud": float(retrieval.get("threshold", 0.0)),
                },
                "origen": str(retrieval.get("source_type", "llm_fallback")),
                "embedding_info": {
                    "dimension": int(retrieval.get("embedding_dimension", 384)),
                    "muestra": list(retrieval.get("embedding_sample", [])),
                },
                "chunks_recuperados": chunks_recuperados,
                "analisis": {
                    "resumen_evidencia": evidence.get("resumen_evidencia", ""),
                    "chunks_usados": evidence.get("chunks_usados", []),
                },
                "respuesta_modelo": evidence,
                "duration_ms": retrieval_duration_ms,
            },
        )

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
                        "datos_backstage": datos_backstage,
                    }
                ),
            )
            generator_model_response = dict(proposal)
            generator_duration_ms = int((time.perf_counter() - started_at) * 1000)
            proposal = _normalize_proposal(
                proposal,
                requested_technologies,
                retained_optionals,
                exclusions,
                datos_backstage,
            )
            yield _event(
                "generador",
                "completed",
                {
                    "iteration": iteration,
                    "proceso": {
                        "origen_evidencia": str(
                            retrieval.get("source_type", "llm_fallback")
                        ),
                        "correcciones_aplicadas": list(corrections),
                    },
                    "analisis": {
                        "topologia": proposal.get("topologia", ""),
                        "justificacion": proposal.get(
                            "justificacion_topologia", ""
                        ),
                        "archivos_propuestos": len(
                            proposal.get("arbol_archivos", [])
                        ),
                        "opcionales_incluidas": proposal.get(
                            "opcionales_incluidas", []
                        ),
                    },
                    "respuesta_modelo": generator_model_response,
                    "duration_ms": generator_duration_ms,
                },
                iteration,
            )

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
                        "datos_backstage": datos_backstage,
                    }
                ),
            )
            if not str(proposal.get("respuesta_usuario") or "").strip():
                raise OrchestrationError(
                    "El generador no produjo respuesta_usuario antes de evaluar."
                )
            evaluator_duration_ms = int((time.perf_counter() - started_at) * 1000)
            yield _event(
                "evaluador",
                "completed",
                {
                    "iteration": iteration,
                    "proceso": {
                        "criterios": [
                            "tecnologías aprobadas",
                            "convenciones obligatorias",
                            "Backstage Software Catalog",
                            "topología y separación",
                            "opcionales excluidos",
                            "compatibilidad con evidencia RAG",
                            "contrato JSON",
                        ]
                    },
                    "analisis": {
                        "aprobado": bool(evaluation.get("aprobado", False)),
                        "puntaje": int(evaluation.get("puntaje", 0)),
                        "observaciones": list(
                            evaluation.get("observaciones", [])
                        ),
                        "correcciones": list(evaluation.get("correcciones", [])),
                    },
                    "respuesta_modelo": evaluation,
                    "duration_ms": evaluator_duration_ms,
                },
                iteration,
            )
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

        assistant_response = str(
            proposal.get("respuesta_usuario")
            or "No fue posible construir una respuesta del asistente."
        )
        serialized = _json_prompt(proposal)
        create_chat_message(session_id, "assistant", assistant_response)
        memory_summary = self._memory.update_after_response(
            session_id, assistant_response
        )
        executable_proposal = (
            serialized
            if source_type not in {"clarification", "policy"}
            and not bool(proposal.get("requiere_aclaracion"))
            and isinstance(proposal.get("tecnologias"), list)
            and isinstance(proposal.get("arbol_archivos"), list)
            and proposal.get("topologia") in {"monorepo", "multirepo"}
            else None
        )
        update_chat_session(
            session_id,
            last_proposal_json=executable_proposal,
            memory_summary=memory_summary,
        )
        yield {
            "event": "done",
            "source_type": source_type,
            "proposal": proposal,
            "memory_summary": memory_summary,
            "message": assistant_response,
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
