"""Environment based settings for the RAG backend."""
from dataclasses import dataclass
import os
from dotenv import load_dotenv
load_dotenv()

@dataclass(frozen=True)
class Settings:
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str = os.getenv("QDRANT_API_KEY", "")
    qdrant_collection: str = os.getenv("QDRANT_COLLECTION", "regulatory_docs")
    
    dense_vector_name: str = os.getenv("QDRANT_DENSE_VECTOR_NAME", "dense")
    sparse_vector_name: str = os.getenv("QDRANT_SPARSE_VECTOR_NAME", "sparse")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_embed_model: str = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
    
    retrieval_mode: str = os.getenv("RETRIEVAL_MODE", "dense").lower()
    reranker_provider: str = os.getenv("RERANKER_PROVIDER", "none").lower()
    cohere_api_key: str = os.getenv("COHERE_API_KEY", "")
    cohere_rerank_model: str = os.getenv("COHERE_RERANK_MODEL", "rerank-v3.5")
    retrieval_candidates: int = int(os.getenv("RETRIEVAL_CANDIDATES", "20"))
    retrieval_top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "5"))

settings = Settings()