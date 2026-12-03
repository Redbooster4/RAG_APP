import logging
import httpx
from config import settings

logger = logging.getLogger(__name__)

def rerank(query: str, documents: list[dict], top_n: int) -> list[dict]:
    if settings.reranker_provider in ("", "none", "off"):
        return documents[:top_n]
    
    response = httpx.post(
        "https://api.cohere.com/v2/rerank",
        headers={"Authorization": f"Bearer {settings.cohere_api_key}"},
        json={
            "model": settings.cohere_rerank_model, 
            "query": query,
            "documents": [item["text"] for item in documents], 
            "top_n": min(top_n, len(documents))
        },
        timeout=30,
    )
    response.raise_for_status()
    ranked = []
    for result in response.json().get("results", []):
        item = dict(documents[result["index"]])
        item["rerank_score"] = result.get("relevance_score")
        ranked.append(item)
    return ranked
