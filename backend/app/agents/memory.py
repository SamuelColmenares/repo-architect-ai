"""Gestiona la memoria resumida de las sesiones de conversación."""

from __future__ import annotations

import json
from typing import Any

from backend.app.db import (
    get_chat_session,
    list_chat_messages,
    update_chat_session,
)


class ConversationMemory:
    """Resume y recupera el contexto reciente de una sesión SQLite.

    Args:
        summary_limit: Máximo de caracteres conservados en el resumen.
        turn_limit: Número máximo de mensajes recientes considerados.

    Returns:
        Un gestor de memoria persistente para sesiones de chat.

    Raises:
        ValueError: Si alguno de los límites no es positivo.
    """

    def __init__(self, summary_limit: int = 2000, turn_limit: int = 8) -> None:
        """Configura los límites de la memoria conversacional.

        Args:
            summary_limit: Máximo de caracteres conservados en el resumen.
            turn_limit: Número máximo de mensajes recientes considerados.

        Returns:
            Ninguno.

        Raises:
            ValueError: Si alguno de los límites no es positivo.
        """

        if summary_limit <= 0 or turn_limit <= 0:
            raise ValueError("Los límites de memoria deben ser positivos.")
        self._summary_limit = summary_limit
        self._turn_limit = turn_limit

    def get_summary(self, session_id: str) -> str:
        """Recupera el resumen activo de una sesión.

        Args:
            session_id: Identificador de la sesión.

        Returns:
            Resumen persistido o una cadena vacía.

        Raises:
            LookupError: Si la sesión no existe.
            sqlite3.Error: Si SQLite no puede leer la sesión.
        """

        return str(get_chat_session(session_id)["memory_summary"])

    def get_recent_turns(
        self, session_id: str, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Obtiene los mensajes más recientes de una sesión.

        Args:
            session_id: Identificador de la sesión.
            limit: Límite opcional que prevalece sobre el configurado.

        Returns:
            Mensajes ordenados cronológicamente con ``role`` y ``content``.

        Raises:
            ValueError: Si ``limit`` no es positivo.
            sqlite3.Error: Si SQLite no puede leer los mensajes.
        """

        result_limit = self._turn_limit if limit is None else limit
        if result_limit <= 0:
            raise ValueError("El límite de turnos debe ser positivo.")
        messages = list_chat_messages(session_id)[-result_limit:]
        return [
            {"role": str(message["role"]), "content": str(message["content"])}
            for message in messages
        ]

    def update_after_response(
        self, session_id: str, assistant_response: str
    ) -> str:
        """Actualiza el resumen persistido después de una respuesta.

        Args:
            session_id: Identificador de la sesión.
            assistant_response: Respuesta final producida por el orquestador.

        Returns:
            El nuevo resumen persistido en ``chat_sessions``.

        Raises:
            LookupError: Si la sesión no existe.
            sqlite3.Error: Si SQLite no puede actualizar la sesión.
        """

        turns = self.get_recent_turns(session_id)
        clean_turns: list[tuple[str, str]] = []
        for turn in turns:
            role = str(turn["role"]).strip()
            content = str(turn["content"]).strip()
            if role == "assistant" and content.startswith("{"):
                try:
                    payload = json.loads(content)
                    if isinstance(payload, dict):
                        content = str(payload.get("respuesta_usuario") or "").strip()
                except json.JSONDecodeError:
                    content = ""
            if content:
                if role == "assistant" and turn is turns[-1]:
                    content = assistant_response.strip()
                if clean_turns and clean_turns[-1] == (role, content):
                    continue
                clean_turns.append((role, content))
        if assistant_response.strip() and (
            not clean_turns or clean_turns[-1][0] != "assistant"
        ):
            clean_turns.append(("assistant", assistant_response.strip()))
        transcript = "\n".join(
            f"{role}: {content}" for role, content in clean_turns
        )
        summary = transcript[-self._summary_limit :]
        update_chat_session(session_id, memory_summary=summary)
        return summary
