"""Proporciona acceso JSON validado al modelo local servido por Ollama."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from backend.app.config import get_settings


class LLMResponseError(ValueError):
    """Indica que Ollama no devolvió un objeto JSON válido tras el reintento.

    Args:
        message: Descripción del error de formato.
        raw_response: Última respuesta cruda entregada por el modelo.

    Returns:
        Una excepción con la respuesta original accesible.

    Raises:
        TypeError: Si los valores suministrados no son cadenas.
    """

    def __init__(self, message: str, raw_response: str) -> None:
        """Inicializa el error de respuesta del modelo.

        Args:
            message: Descripción del error de formato.
            raw_response: Última respuesta cruda entregada por el modelo.

        Returns:
            Ninguno.

        Raises:
            No genera excepciones adicionales.
        """

        super().__init__(message)
        self.raw_response = raw_response


class LLMClient:
    """Envuelve ChatOpenAI con validación y reintento de respuestas JSON.

    Args:
        Ninguno.

    Returns:
        Una instancia conectada de forma diferida con el cliente de Ollama.

    Raises:
        ValueError: Si la configuración del modelo no es válida.
    """

    def __init__(self) -> None:
        """Configura el cliente compatible con Ollama usando los ajustes del entorno.

        Args:
            Ninguno.

        Returns:
            Ninguno.

        Raises:
            ValueError: Si la configuración del modelo es inválida.
        """

        settings = get_settings()
        self._client = ChatOpenAI(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            api_key="ollama",
            temperature=0.1,
        )

    @staticmethod
    def _decode_object(raw_response: str) -> dict[str, Any]:
        """Limpia Markdown y extrae el primer objeto JSON válido."""

        cleaned = re.sub(
            r"```(?:json)?\s*",
            "",
            raw_response.strip(),
            flags=re.IGNORECASE,
        ).replace("```", "")
        decoder = json.JSONDecoder()
        for match in re.finditer(r"\{", cleaned):
            try:
                value, _ = decoder.raw_decode(cleaned[match.start() :])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
        raise json.JSONDecodeError("No se encontró un objeto JSON válido.", cleaned, 0)

    def invoke_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Invoca Ollama y devuelve un objeto JSON con un único reintento.

        Args:
            system_prompt: Instrucciones de sistema para el agente.
            user_prompt: Contexto serializable y solicitud del agente.

        Returns:
            Diccionario JSON producido y validado desde la respuesta del modelo.

        Raises:
            LLMResponseError: Si ambas respuestas no contienen JSON válido.
            Exception: Si Ollama o el transporte de LangChain falla.
        """

        messages: list[SystemMessage | HumanMessage] = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        last_response = ""
        last_error: json.JSONDecodeError | None = None
        for attempt in range(2):
            response = self._client.invoke(messages)
            last_response = str(response.content)
            try:
                return self._decode_object(last_response)
            except json.JSONDecodeError as error:
                last_error = error
                if attempt == 0:
                    messages = [
                        SystemMessage(content=system_prompt),
                        HumanMessage(
                            content=(
                                f"{user_prompt}\n\nLa respuesta anterior no fue JSON "
                                "válido. Devuelve exclusivamente un objeto JSON."
                            )
                        ),
                    ]
        raise LLMResponseError(
            f"No fue posible obtener JSON válido del modelo: {last_error}",
            last_response,
        )
