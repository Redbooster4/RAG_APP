"""Compatibility facade for scripts that used the former QA module."""
from retrieval import retrieve


def retrieve_documents(q: str, k: int = 5):
    return [(item, item["score"]) for item in retrieve(q, k=k)]
