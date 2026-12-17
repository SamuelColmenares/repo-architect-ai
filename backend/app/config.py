"""Carga la configuración del proyecto y crea sus directorios de datos."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


APPROVED_TECHNOLOGIES: tuple[str, ...] = (
    "Python/FastAPI",
    "Node/TypeScript",
    "Java/Spring Boot",
    "React/Vite/HeroUI v3/Tailwind v4",
    "Angular con SSR",
)
APPROVED_LIFECYCLES: tuple[str, ...] = ("developing", "test", "production")
UNAPPROVED_TECH_MESSAGE = "tecnologias no aprobadas reglas de la compañia"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


@dataclass(frozen=True)
class Settings:
    """Representa la configuración inmutable de la aplicación.

    Args:
        ollama_base_url: URL base compatible con la API de Ollama.
        ollama_model: Nombre del modelo local de generación.
        embedding_model: Identificador del modelo de embeddings.
        rag_similarity_threshold: Umbral mínimo de similitud para RAG.
        rag_top_k: Número máximo de fragmentos que recuperará RAG.
        max_evaluator_iterations: Máximo de ciclos de evaluación permitidos.
        github_token: Token opcional para integración con GitHub.
        github_username: Usuario opcional de GitHub.
        git_author_name: Nombre usado solo en commits de repositorios generados.
        git_author_email: Correo usado solo en commits de repositorios generados.
        hf_hub_disable_symlinks_warning: Bandera para avisos de enlaces simbólicos.
        project_root: Ruta absoluta de la raíz del proyecto.
        data_dir: Ruta absoluta del directorio principal de datos.
        database_path: Ruta absoluta de la base de datos SQLite.
        deeplake_dir: Ruta absoluta del almacén Deep Lake.
        uploads_dir: Ruta absoluta para archivos cargados.
        generated_repos_dir: Ruta absoluta para repositorios generados.
    """

    ollama_base_url: str
    ollama_model: str
    embedding_model: str
    rag_similarity_threshold: float
    rag_top_k: int
    max_evaluator_iterations: int
    github_token: str
    github_username: str
    git_author_name: str
    git_author_email: str
    hf_hub_disable_symlinks_warning: int
    project_root: Path
    data_dir: Path
    database_path: Path
    deeplake_dir: Path
    uploads_dir: Path
    generated_repos_dir: Path


def _parse_float(name: str, default: str) -> float:
    """Convierte una variable de entorno en número decimal.

    Args:
        name: Nombre de la variable de entorno.
        default: Valor usado cuando la variable no está definida.

    Returns:
        El valor decimal configurado.

    Raises:
        ValueError: Si el valor configurado no representa un número decimal.
    """

    return float(os.getenv(name, default))


def _parse_int(name: str, default: str) -> int:
    """Convierte una variable de entorno en número entero.

    Args:
        name: Nombre de la variable de entorno.
        default: Valor usado cuando la variable no está definida.

    Returns:
        El valor entero configurado.

    Raises:
        ValueError: Si el valor configurado no representa un número entero.
    """

    return int(os.getenv(name, default))


def get_settings() -> Settings:
    """Carga las variables de entorno y devuelve la configuración de la aplicación.

    Returns:
        Una instancia inmutable con valores y rutas absolutas resueltas.

    Raises:
        ValueError: Si una variable numérica contiene un valor inválido.
        OSError: Si no es posible crear los directorios de datos.
    """

    load_dotenv(PROJECT_ROOT / "secrets" / ".env")
    deeplake_dir = DATA_DIR / "deeplake_db"
    uploads_dir = DATA_DIR / "uploads"
    generated_repos_dir = DATA_DIR / "generated_repos"
    for directory in (DATA_DIR, deeplake_dir, uploads_dir, generated_repos_dir):
        directory.mkdir(parents=True, exist_ok=True)

    return Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
        embedding_model=os.getenv(
            "EMBEDDING_MODEL",
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        ),
        rag_similarity_threshold=_parse_float("RAG_SIMILARITY_THRESHOLD", "0.35"),
        rag_top_k=_parse_int("RAG_TOP_K", "5"),
        max_evaluator_iterations=_parse_int("MAX_EVALUATOR_ITERATIONS", "3"),
        github_token=os.getenv("GITHUB_TOKEN", ""),
        github_username=os.getenv("GITHUB_USERNAME", ""),
        git_author_name=os.getenv("GIT_AUTHOR_NAME", "scafolding-ia-user"),
        git_author_email=os.getenv(
            "GIT_AUTHOR_EMAIL",
            "scafolding-ia-user@users.noreply.github.com",
        ),
        hf_hub_disable_symlinks_warning=_parse_int(
            "HF_HUB_DISABLE_SYMLINKS_WARNING", "1"
        ),
        project_root=PROJECT_ROOT,
        data_dir=DATA_DIR,
        database_path=DATA_DIR / "app.db",
        deeplake_dir=deeplake_dir,
        uploads_dir=uploads_dir,
        generated_repos_dir=generated_repos_dir,
    )
