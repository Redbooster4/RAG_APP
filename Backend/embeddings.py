"""Embedding configuration. Keep the indexed Nomic model unchanged."""
from functools import lru_cache
from langchain_ollama import OllamaEmbeddings
from config import settings

@lru_cache(maxsize=1)
def get_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        model=settings.ollama_embed_model, 
        base_url=settings.ollama_base_url
    )