"""Ingiere documentos locales en SQLite y en el almacén vectorial Deep Lake."""

from __future__ import annotations

import hashlib
from pathlib import Path
from threading import Lock
from typing import Any

import deeplake
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from backend.app.config import get_settings
from backend.app.db import (
    create_document,
    get_document_by_sha256,
    get_knowledge_stats,
    list_documents,
    update_document,
)


EMBEDDING_DIMENSION = 384
MIN_USEFUL_CHARS_PER_PAGE = 20
_DATASET_LOCK = Lock()
_embedding_model: HuggingFaceEmbeddings | None = None


class DuplicateDocumentError(ValueError):
    """Indica que un archivo con contenido idéntico ya fue indexado.

    Args:
        message: Descripción legible del conflicto.
        document: Metadatos del documento previamente registrado.

    Returns:
        Una excepción lista para propagarse como conflicto de contenido.

    Raises:
        TypeError: Si los metadatos no son un diccionario válido.
    """

    def __init__(self, message: str, document: dict[str, Any]) -> None:
        """Inicializa el error controlado de documento duplicado.

        Args:
            message: Descripción legible del conflicto.
            document: Metadatos del documento previamente registrado.

        Returns:
            Ninguno.

        Raises:
            No genera excepciones adicionales.
        """

        super().__init__(message)
        self.document = document


class UnsupportedDocumentError(ValueError):
    """Indica que el formato o contenido del documento no es admisible.

    Args:
        message: Descripción legible de la restricción incumplida.

    Returns:
        Una excepción lista para indicar el documento rechazado.

    Raises:
        TypeError: Si ``message`` no es una cadena.
    """


def _get_embedding_model() -> HuggingFaceEmbeddings:
    """Devuelve el modelo de embeddings de ingesta cargado en memoria."""

    global _embedding_model
    if _embedding_model is None:
        settings = get_settings()
        _embedding_model = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embedding_model


def _knowledge_base_path() -> Path:
    """Resuelve la ruta local del almacén vectorial."""

    return get_settings().deeplake_dir / "knowledge_base"


def _open_or_create_dataset() -> Any:
    """Abre el almacén local o crea sus tensores si todavía no existe."""

    dataset_path = _knowledge_base_path()
    if not dataset_path.exists():
        dataset = deeplake.empty(
            str(dataset_path),
            overwrite=False,
            verbose=False,
        )
        dataset.create_tensor("text", htype="text", verbose=False)
        dataset.create_tensor("embedding", htype="generic", verbose=False)
        dataset.create_tensor("metadata", htype="json", verbose=False)
        dataset.commit()
        return dataset
    dataset = deeplake.load(str(dataset_path), read_only=False, verbose=False)
    dataset.checkout("main")
    return dataset


def _file_sha256(file_path: Path) -> str:
    """Calcula la huella SHA-256 de un archivo."""

    digest = hashlib.sha256()
    with file_path.open("rb") as file_stream:
        for block in iter(lambda: file_stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _extract_pdf(file_path: Path) -> list[dict[str, Any]]:
    """Extrae páginas digitales de un PDF mediante pypdf."""

    try:
        reader = PdfReader(str(file_path))
        pages = [
            {"page": index, "text": (page.extract_text() or "").strip()}
            for index, page in enumerate(reader.pages, start=1)
        ]
    except Exception as error:
        raise UnsupportedDocumentError(
            f"No fue posible leer el PDF {file_path.name}: {error}"
        ) from error
    if not pages or not any(
        len("".join(page["text"].split())) >= MIN_USEFUL_CHARS_PER_PAGE
        for page in pages
    ):
        raise UnsupportedDocumentError(
            "El PDF no contiene una capa de texto útil por página. "
            "Solo se admiten PDFs en modo texto, no documentos escaneados."
        )
    return pages


def _extract_document(file_path: Path) -> tuple[list[dict[str, Any]], int | None]:
    """Extrae el contenido según la extensión admitida."""

    extension = file_path.suffix.lower()
    if extension == ".pdf":
        pages = _extract_pdf(file_path)
        return pages, len(pages)
    if extension == ".md":
        text = file_path.read_text(encoding="utf-8", errors="strict").strip()
        if not text:
            raise UnsupportedDocumentError("El archivo Markdown está vacío.")
        return [{"page": 1, "text": text}], 1
    raise UnsupportedDocumentError(
        "Formato no admitido. Solo se permiten archivos .pdf y .md."
    )


def _split_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Divide páginas preservando número de página y orden."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
    )
    chunks: list[dict[str, Any]] = []
    for page in pages:
        for fragment in splitter.split_text(str(page["text"])):
            chunks.append(
                {
                    "page": int(page["page"]),
                    "chunk_index": len(chunks),
                    "text": fragment,
                }
            )
    return chunks


def ingest_file(file_path: str | Path) -> dict[str, Any]:
    """Valida, fragmenta e indexa un archivo PDF o Markdown.

    Args:
        file_path: Ruta absoluta o relativa del documento a indexar.

    Returns:
        Metadatos y métricas del documento persistido.

    Raises:
        FileNotFoundError: Si el archivo no existe.
        DuplicateDocumentError: Si el contenido ya fue indexado.
        UnsupportedDocumentError: Si el formato o texto no son admisibles.
        UnicodeError: Si un Markdown no está codificado en UTF-8.
        RuntimeError: Si los embeddings no tienen la dimensión esperada.
        Exception: Si la extracción, el modelo o Deep Lake no pueden procesar el archivo.
    """

    path = Path(file_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"No existe el archivo {path}.")
    sha256 = _file_sha256(path)
    existing = get_document_by_sha256(sha256)
    if existing is not None:
        raise DuplicateDocumentError(
            "El documento ya existe en la base de conocimiento.",
            dict(existing),
        )
    pages, page_count = _extract_document(path)
    chunks = _split_pages(pages)
    if not chunks:
        raise UnsupportedDocumentError(
            "No fue posible generar fragmentos útiles del documento."
        )
    total_chars = sum(len(str(page["text"])) for page in pages)
    document = create_document(
        filename=path.name,
        file_type=path.suffix.lower(),
        sha256=sha256,
        pages=page_count,
        chunks_count=0,
        total_chars=total_chars,
        status="processing",
    )
    try:
        vectors = _get_embedding_model().embed_documents(
            [str(chunk["text"]) for chunk in chunks]
        )
        if any(len(vector) != EMBEDDING_DIMENSION for vector in vectors):
            raise RuntimeError(
                f"El modelo debe generar embeddings de {EMBEDDING_DIMENSION} dimensiones."
            )
        with _DATASET_LOCK:
            dataset = _open_or_create_dataset()
            dataset.checkout("main")
            for chunk, vector in zip(chunks, vectors, strict=True):
                metadata = {
                    "chunk_id": f"{int(document['id'])}:{int(chunk['chunk_index'])}",
                    "doc_id": int(document["id"]),
                    "filename": path.name,
                    "page": int(chunk["page"]),
                    "chunk_index": int(chunk["chunk_index"]),
                }
                dataset.append(
                    {
                        "text": str(chunk["text"]),
                        "embedding": vector,
                        "metadata": metadata,
                    }
                )
            dataset.commit()
        updated = update_document(
            int(document["id"]),
            chunks_count=len(chunks),
            status="indexed",
        )
        return dict(updated)
    except Exception:
        update_document(int(document["id"]), status="error")
        raise


def list_knowledge_documents() -> dict[str, Any]:
    """Lista documentos indexados y estadísticas globales.

    Args:
        Ninguno.

    Returns:
        Diccionario con ``documents`` y métricas agregadas.

    Raises:
        sqlite3.Error: Si SQLite no puede consultar los registros.
    """

    documents = [dict(document) for document in list_documents()]
    return {"documents": documents, "stats": get_knowledge_stats()}


