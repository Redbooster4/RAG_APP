import logging
from typing import Any

from qdrant_client import QdrantClient

from config import settings
from embeddings import get_embeddings
from reranker import rerank
logger = logging.getLogger(__name__)

def qdrant_client() -> QdrantClient:
    if not settings.qdrant_url: 
        raise RuntimeError("QDRANT_URL is not configured")
    return QdrantClient(
        url=settings.qdrant_url, 
        api_key=settings.qdrant_api_key
    )

def _field(payload: dict, *keys: str) -> Any:
    for key in keys:
        if key in payload:
            return payload[key]
    return None

def retrieve(query: str,*, mode:str|None=None, k: int|None=None,
             use_reranker: bool=False) -> list[dict]:

    selected_mode = (mode if mode is not None else settings.retrieval_mode).strip().lower()
    if selected_mode != "dense":
        raise ValueError(
            f"Unsupported retrieval mode: {selected_mode or '(empty)'}. Only 'dense' is available."
        )

    limit=k or settings.retrieval_top_k
    if use_reranker:
        candidates=max(limit, settings.retrieval_candidates)
    else:
        candidates=limit
        
    vector = get_embeddings().embed_query(query)
    client = qdrant_client()
    try:
        collection = client.get_collection(settings.qdrant_collection)
        vector_config = collection.config.params.vectors
        query_args = {
            "collection_name": settings.qdrant_collection,
            "query": vector,
            "limit": candidates,
            "with_payload": True,
        }
        if isinstance(vector_config, dict):
            if settings.dense_vector_name not in vector_config:
                available = ", ".join(sorted(vector_config))
                raise RuntimeError(
                    f"Configured dense vector '{settings.dense_vector_name}' is not present "
                    f"in collection '{settings.qdrant_collection}'. Available vectors: {available}."
                )
            query_args["using"] = settings.dense_vector_name

        result = client.query_points(
            **query_args,
        )
    finally:
        client.close()
    
    documents=[]
    for point in result.points:
        payload = point.payload or {}
        
        if isinstance(payload.get("metadata"), dict):
            metadata = payload.get("metadata") 
        else: metadata={}
        
        text = _field(payload, "content", "page_content", "text", "chunk")
        if not isinstance(text, str):
            continue
        combined = {**payload, **metadata}
        
        documents.append({
            "id": str(point.id), "text": text, "score": float(point.score),
            "document": _field(combined, "file_name", "filename", "fileName", "source", "document_name"),
            "metadata": combined,
            "source": {
                "file_name": _field(combined, "file_name", "filename", "fileName", "source"),
                "file_id": _field(combined, "file_id", "fileId"),
                "page_number": _field(combined, "page_number", "page"),
                "page_start": combined.get("page_start"), "page_end": combined.get("page_end"),
                "section": _field(combined, "section", "article"),
                "document_version": _field(combined, "document_version", "version"),
                "ingested_at": _field(combined, "ingested_at", "ingestion_timestamp"),
            },
        })
    if use_reranker:
        documents = rerank(query, documents, limit)
    return documents[:limit]
