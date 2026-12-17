"""Publica scaffolding local en GitHub sin persistir el PAT en Git."""

from __future__ import annotations

import subprocess
import re
from logging import getLogger
from pathlib import Path
from typing import Any

import requests

from backend.app.config import get_settings

logger = getLogger(__name__)


class GitHubPublishError(RuntimeError):
    """Indica un fallo controlado al crear o publicar el repositorio remoto.

    Args:
        message: Descripción segura para el usuario.

    Returns:
        Una excepción lista para traducirse a una respuesta HTTP.

    Raises:
        TypeError: Si ``message`` no es una cadena.
    """

    def __init__(
        self,
        message: str,
        code: str = "github_publish_error",
        logs: list[str] | None = None,
    ) -> None:
        """Inicializa un error de publicación con contexto seguro.

        Args:
            message: Mensaje legible para el usuario.
            code: Identificador estable del fallo.
            logs: Pasos y resultados sanitizados de la publicación.

        Returns:
            Ninguno.

        Raises:
            TypeError: Si ``message`` o ``code`` no son cadenas.
        """

        super().__init__(message)
        self.code = code
        self.logs = logs or []


def _run_git(
    arguments: list[str],
    local_path: Path,
    operation: str,
    logs: list[str],
) -> subprocess.CompletedProcess[str]:
    logs.append(f"Iniciando {operation}.")
    completed = subprocess.run(
        arguments,
        cwd=local_path,
        check=True,
        capture_output=True,
        text=True,
    )
    logs.append(f"{operation}: completado.")
    return completed


def _safe_git_error(
    error: subprocess.CalledProcessError,
    logs: list[str],
) -> GitHubPublishError:
    output = (error.stderr or error.stdout or "").strip()
    lowered = output.lower()
    if "workflow" in lowered and (
        "refusing to allow" in lowered or "scope" in lowered
    ):
        message = (
            "GitHub rechazó el push porque el PAT no tiene el scope workflow "
            "necesario para publicar .github/workflows/ci.yml."
        )
        code = "missing_workflow_scope"
    elif "authentication failed" in lowered or "could not read username" in lowered:
        message = "GitHub rechazó la autenticación durante el push."
        code = "git_authentication_failed"
    else:
        message = "Git no pudo completar la publicación del repositorio."
        code = "git_command_failed"
    token = get_settings().github_token
    sanitized_output = re.sub(
        r"https://x-access-token:[^@\s]+@",
        "https://[REDACTED]@",
        output.replace(token, "[REDACTED]") if token else output,
        flags=re.IGNORECASE,
    ).strip()
    logs.append(f"Git finalizó con código {error.returncode}: {sanitized_output}")
    logger.error("GitHub publish failed: %s", message)
    return GitHubPublishError(message, code, logs)


def _github_error(
    response: requests.Response,
    logs: list[str],
) -> GitHubPublishError:
    messages = {
        401: "El token de GitHub es inválido o está vencido.",
        403: "El PAT no tiene permisos suficientes para crear o publicar repositorios.",
        422: "GitHub rechazó el nombre porque el repositorio ya existe o no es válido.",
    }
    message = messages.get(
        response.status_code,
        f"GitHub rechazó la operación con estado {response.status_code}.",
    )
    logs.append(f"GitHub API /user/repos respondió {response.status_code}.")
    logger.error("GitHub repository creation failed: %s", message)
    return GitHubPublishError(message, f"github_api_{response.status_code}", logs)


def publish_repository(
    local_path: str | Path,
    repo_name: str,
    description: str,
    private: bool = True,
) -> dict[str, str]:
    """Crea el repositorio remoto, confirma el scaffolding y publica ``main``.

    Args:
        local_path: Ruta absoluta del repositorio materializado.
        repo_name: Nombre normalizado del repositorio.
        description: Descripción visible en GitHub.
        private: Si el repositorio remoto debe ser privado.

    Returns:
        URL web, URL de clonación y rama predeterminada de GitHub.

    Raises:
        GitHubPublishError: Si faltan credenciales, GitHub rechaza la operación o
            Git no puede inicializar, confirmar o publicar el repositorio.
    """

    settings = get_settings()
    if not settings.github_token or not settings.github_username:
        raise GitHubPublishError(
            "Configure GITHUB_TOKEN y GITHUB_USERNAME en secrets/.env.",
            "missing_github_credentials",
            ["Validación de credenciales: incompleta."],
        )
    repository_path = Path(local_path).resolve()
    if not repository_path.is_dir():
        raise GitHubPublishError(
            "No existe la ruta local del repositorio generado.",
            "local_repository_missing",
            ["Validación de ruta local: no encontrada."],
        )
    publication_logs = ["Credenciales y ruta local verificadas."]
    logger.info("Starting GitHub publication for repository %s", repo_name)
    try:
        response = requests.post(
            "https://api.github.com/user/repos",
            headers={
                "Authorization": f"Bearer {settings.github_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={
                "name": repo_name,
                "description": description,
                "private": private,
                "auto_init": False,
            },
            timeout=30,
        )
    except requests.RequestException as error:
        publication_logs.append("GitHub API no respondió correctamente.")
        logger.error("GitHub API connection failed for %s", repo_name)
        raise GitHubPublishError(
            "No fue posible conectar con la API de GitHub.",
            "github_connection_error",
            publication_logs,
        ) from error
    if not response.ok:
        raise _github_error(response, publication_logs)
    publication_logs.append("Repositorio remoto creado en GitHub.")
    payload: dict[str, Any] = response.json()
    html_url = str(payload.get("html_url") or "")
    clone_url = str(
        payload.get("clone_url")
        or f"https://github.com/{settings.github_username}/{repo_name}.git"
    )
    default_branch = str(payload.get("default_branch") or "main")
    clean_remote = clone_url
    authenticated_remote = clone_url.replace(
        "https://",
        f"https://x-access-token:{settings.github_token}@",
        1,
    )
    try:
        _run_git(
            ["git", "init", "-b", "main"],
            repository_path,
            "inicialización Git",
            publication_logs,
        )
        _run_git(
            ["git", "add", "."],
            repository_path,
            "preparación de archivos",
            publication_logs,
        )
        _run_git(
            [
                "git",
                "-c",
                f"user.name={settings.git_author_name}",
                "-c",
                f"user.email={settings.git_author_email}",
                "commit",
                "-m",
                "chore: initial scaffolding and Backstage catalog manifests",
            ],
            repository_path,
            "creación del commit inicial",
            publication_logs,
        )
        _run_git(
            ["git", "remote", "add", "origin", authenticated_remote],
            repository_path,
            "configuración temporal del remoto",
            publication_logs,
        )
        try:
            _run_git(
                ["git", "push", "-u", "origin", "main"],
                repository_path,
                "publicación de la rama main",
                publication_logs,
            )
        finally:
            _run_git(
                ["git", "remote", "set-url", "origin", clean_remote],
                repository_path,
                "limpieza de la URL remota",
                publication_logs,
            )
    except subprocess.CalledProcessError as error:
        raise _safe_git_error(error, publication_logs) from None
    except OSError as error:
        publication_logs.append(f"Git no pudo ejecutarse: {error.__class__.__name__}.")
        logger.error("Git executable failed for %s", repo_name)
        raise GitHubPublishError(
            "Git no está disponible o no pudo acceder al repositorio local.",
            "git_unavailable",
            publication_logs,
        ) from error
    logger.info("GitHub publication completed for %s", repo_name)
    return {
        "github_url": html_url,
        "clone_url": clean_remote,
        "default_branch": default_branch,
    }
