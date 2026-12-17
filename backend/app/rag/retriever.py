"""Recupera fragmentos de conocimiento mediante similitud coseno local."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import deeplake
import numpy as np
from langchain_huggingface import HuggingFaceEmbeddings

from backend.app.config import get_settings


EMBEDDING_DIMENSION = 384
_embedding_model: HuggingFaceEmbeddings | None = None


def _get_embedding_model() -> HuggingFaceEmbeddings:
    """Devuelve una única instancia de embeddings reutilizable."""

    global _embedding_model
    if _embedding_model is None:
        settings = get_settings()
        _embedding_model = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embedding_model


def _cosine_scores(query: np.ndarray, vectors: np.ndarray) -> np.ndarray:
    """Calcula similitudes coseno entre una consulta y varios vectores."""

    if vectors.size == 0:
        return np.empty(0, dtype=np.float32)
    if vectors.ndim != 2 or query.shape != (vectors.shape[1],):
        raise ValueError("Las dimensiones de los embeddings no son compatibles.")
    denominators = np.linalg.norm(vectors, axis=1) * np.linalg.norm(query)
    return np.divide(
        vectors @ query,
        denominators,
        out=np.zeros(vectors.shape[0], dtype=np.float32),
        where=denominators > 0,
    )


def _knowledge_base_path() -> Path:
    """Resuelve la ruta del almacén Deep Lake."""

    return get_settings().deeplake_dir / "knowledge_base"


def retrieve(query: str, top_k: int | None = None) -> dict[str, Any]:
    """Recupera los fragmentos más similares a una consulta.

    Args:
        query: Consulta técnica cuya evidencia debe recuperarse.
        top_k: Máximo de fragmentos a devolver; usa configuración si es ``None``.

    Returns:
        Fragmentos ordenados, muestra del embedding, puntaje y origen elegido.

    Raises:
        ValueError: Si la consulta está vacía, ``top_k`` no es positivo o las
            dimensiones vectoriales son incompatibles.
        RuntimeError: Si el modelo no produce embeddings de 384 dimensiones.
        Exception: Si Deep Lake no puede abrir o leer el almacén existente.
    """

    normalized_query = query.strip()
    if not normalized_query:
        raise ValueError("La consulta RAG no puede estar vacía.")
    settings = get_settings()
    result_limit = settings.rag_top_k if top_k is None else top_k
    if result_limit <= 0:
        raise ValueError("top_k debe ser mayor que cero.")
    query_vector = np.asarray(
        _get_embedding_model().embed_query(normalized_query), dtype=np.float32
    )
    if query_vector.shape != (EMBEDDING_DIMENSION,):
        raise RuntimeError(
            f"El modelo debe generar embeddings de {EMBEDDING_DIMENSION} dimensiones."
        )
    dataset_path = _knowledge_base_path()
    chunks: list[dict[str, Any]] = []
    if dataset_path.exists():
        dataset = deeplake.load(
            str(dataset_path),
            read_only=True,
            verbose=False,
        )
        dataset.checkout("main")
        if len(dataset) > 0:
            vectors = np.asarray(dataset["embedding"].numpy(), dtype=np.float32)
            scores = _cosine_scores(query_vector, vectors)
            texts = dataset["text"].data(aslist=True)["value"]
            metadata_values = dataset["metadata"].data(aslist=True)["value"]
            indices = np.argsort(scores)[::-1][: min(result_limit, len(scores))]
            for index_value in indices:
                index = int(index_value)
                metadata = dict(metadata_values[index])
                text = str(texts[index])
                chunks.append(
                    {
                        "chunk_id": str(metadata["chunk_id"]),
                        "filename": str(metadata["filename"]),
                        "page": int(metadata["page"]),
                        "chunk_index": int(metadata["chunk_index"]),
                        "score": float(scores[index]),
                        "text_preview": text[:300],
                        "text": text,
                    }
                )
    best_score = float(chunks[0]["score"]) if chunks else 0.0
    source_type = (
        "rag"
        if chunks and best_score >= settings.rag_similarity_threshold
        else "llm_fallback"
    )
    return {
        "query": normalized_query,
        "source_type": source_type,
        "threshold": settings.rag_similarity_threshold,
        "best_score": best_score,
        "embedding_sample": query_vector[:8].tolist(),
        "embedding_dimension": EMBEDDING_DIMENSION,
        "chunks": chunks,
    }
