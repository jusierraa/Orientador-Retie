"""
============================================================================
ORIENTADOR RETIE - Módulo RAG (Retrieval-Augmented Generation)
============================================================================
Descripción: Módulo de infraestructura para recuperación semántica del RETIE
Arquitectura: Adapter Pattern sobre LangChain + ChromaDB
============================================================================
"""

from .document_processor import RetieDocumentProcessor
from .vector_store import RetieVectorStore, OpenAIEmbeddingAdapter

__all__ = ["RetieDocumentProcessor", "RetieVectorStore", "OpenAIEmbeddingAdapter"]
