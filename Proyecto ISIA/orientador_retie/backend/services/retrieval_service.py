"""
============================================================================
ORIENTADOR RETIE - Servicio de Recuperación RAG
============================================================================
Descripción: Capa de servicio que orquesta la búsqueda semántica en ChromaDB
             para recuperar los fragmentos del RETIE más relevantes a un
             hallazgo del análisis visual de instalaciones eléctricas.

             Posición en la arquitectura (Clean Architecture):
               Controller (FastAPI)
                 ↓  llama a
               RetrievalService          ← este módulo
                 ↓  delega en
               RetieVectorStore (RAG)
                 ↓  consulta
               ChromaDB

Responsabilidad única (SRP):
  Este servicio SOLO recupera fragmentos. No genera embeddings, no
  interpreta resultados, no clasifica riesgos. Esas responsabilidades
  pertenecen a otros servicios (VisionService, RiskService).

Autor: Backend Development Team
Fecha: Abril 2026

Patrones aplicados:
  - Service Layer: Desacopla el controlador de la infraestructura RAG.
  - Dependency Injection: El controlador recibe el servicio vía Depends(),
    lo que facilita el testing con mocks.
============================================================================
"""

import logging
from typing import List

from fastapi import Depends

from config import Settings, get_settings_dependency
from rag.vector_store import RetieVectorStore
from schemas import RetieFragment

logger = logging.getLogger(__name__)


# ============================================================================
# Clase principal: RetrievalService
# ============================================================================


class RetrievalService:
    """
    Servicio de recuperación semántica sobre el reglamento RETIE.

    Recibe el texto de un hallazgo del análisis visual y devuelve los
    ``top_k`` fragmentos del RETIE más relevantes para ese hallazgo,
    listos para ser enviados al LLM o al controlador FastAPI.

    La conversión de ``List[Document]`` → ``List[RetieFragment]`` ocurre
    aquí, manteniendo a los controladores libres de dependencias de LangChain.

    Attributes:
        _vector_store: Instancia de RetieVectorStore (inyectada en __init__).

    Example:
        >>> service = RetrievalService(vector_store=store)
        >>> fragments = service.find_relevant_fragments(
        ...     query_text="cable expuesto sin protección en tablero eléctrico",
        ...     top_k=3,
        ... )
        >>> for f in fragments:
        ...     print(f.similarity_score, f.fragment_text[:80])
    """

    def __init__(self, vector_store: RetieVectorStore) -> None:
        """
        Inicializa el servicio con el almacén vectorial inyectado.

        Args:
            vector_store: Instancia de RetieVectorStore. En producción se
                          obtiene vía ``get_retrieval_service()``; en tests
                          se puede inyectar un mock.
        """
        self._vector_store = vector_store

    # -------------------------------------------------------------------------
    # API pública
    # -------------------------------------------------------------------------

    def find_relevant_fragments(
        self,
        query_text: str,
        top_k: int = 3,
    ) -> List[RetieFragment]:
        """
        Busca los fragmentos del RETIE más relevantes para un hallazgo dado.

        Flujo interno:
          1. Validar que ``query_text`` no esté vacío.
          2. Llamar a ``RetieVectorStore.similarity_search(query_text, k=top_k)``.
          3. Mapear cada ``Document`` de LangChain a un ``RetieFragment`` tipado.
          4. Retornar la lista ordenada por similitud descendente.

        Args:
            query_text: Texto del hallazgo del análisis visual. Ejemplo:
                        "cable sin aislamiento visible en tablero de distribución".
            top_k:      Número de fragmentos a recuperar. Default 3.

        Returns:
            List[RetieFragment]: Fragmentos relevantes del RETIE ordenados
            de mayor a menor similitud. Puede ser lista vacía si ChromaDB
            no contiene datos aún.

        Raises:
            ValueError: Si ``query_text`` está vacío o ``top_k`` < 1.
            RuntimeError: Si ChromaDB no está disponible o la API de OpenAI falla.
        """
        self._validate_input(query_text, top_k)

        logger.info(f"Buscando fragmentos RETIE | " f"query='{query_text[:70]}...' | top_k={top_k}")

        try:
            documents = self._vector_store.similarity_search(
                query=query_text,
                k=top_k,
            )
        except ValueError as e:
            # La colección está vacía: el pipeline de ingestión no se ejecutó
            logger.warning(f"ChromaDB vacío: {e}")
            return []
        except RuntimeError as e:
            logger.error(f"Error en búsqueda vectorial: {e}")
            raise

        fragments = [self._document_to_fragment(doc) for doc in documents]

        logger.info(
            f"Recuperación completada: {len(fragments)} fragmentos | "
            f"scores: {[f.similarity_score for f in fragments]}"
        )
        return fragments

    def is_ready(self) -> bool:
        """
        Verifica si el servicio está operativo (ChromaDB indexado y disponible).

        Útil para el health check del backend: si ChromaDB está vacío, el
        sistema RAG aún no puede responder consultas.

        Returns:
            bool: True si la colección tiene documentos indexados.
        """
        try:
            return self._vector_store.is_populated()
        except Exception as e:
            logger.warning(f"No se pudo verificar estado de ChromaDB: {e}")
            return False

    def collection_status(self) -> dict:
        """
        Retorna el estado de la colección ChromaDB para el health check.

        Returns:
            dict: Información de la colección (nombre, total docs, estado).
        """
        return self._vector_store.collection_info()

    # -------------------------------------------------------------------------
    # Métodos privados
    # -------------------------------------------------------------------------

    @staticmethod
    def _validate_input(query_text: str, top_k: int) -> None:
        """
        Valida los parámetros de entrada antes de llamar a ChromaDB.

        Args:
            query_text: Texto de la consulta.
            top_k:      Número de resultados a recuperar.

        Raises:
            ValueError: Si alguno de los parámetros es inválido.
        """
        if not query_text or not query_text.strip():
            raise ValueError(
                "El texto de consulta no puede estar vacío. "
                "Proporciona la descripción del hallazgo visual."
            )
        if top_k < 1:
            raise ValueError(f"top_k debe ser al menos 1. Valor recibido: {top_k}")

    @staticmethod
    def _document_to_fragment(document) -> RetieFragment:
        """
        Mapea un ``langchain.schema.Document`` a un ``RetieFragment``.

        Extrae y normaliza los campos de metadata guardados durante la
        ingestión (``document_processor.py`` → ``vector_store.py``).

        Metadata esperada (del pipeline de ingestión):
          - page (int, 0-indexed)  → se convierte a base 1 para el usuario
          - similarity_score (float)
          - source (str)
          - regulation (str)
          - chunk_index (int)

        Args:
            document: Instancia de ``langchain.schema.Document``.

        Returns:
            RetieFragment: DTO limpio para el controlador FastAPI.
        """
        meta = document.metadata

        # page viene 0-indexed del PyPDFLoader; se expone en base 1 al usuario
        raw_page = meta.get("page", 0)
        page_number = int(raw_page) + 1 if isinstance(raw_page, (int, float)) else 1

        return RetieFragment(
            fragment_text=document.page_content,
            page_number=page_number,
            similarity_score=float(meta.get("similarity_score", 0.0)),
            source_document=str(meta.get("source", "RETIE.pdf")),
            regulation=str(meta.get("regulation", "RETIE - Resolución 90708 de 2013")),
            chunk_index=int(meta.get("chunk_index", 0)),
        )


# ============================================================================
# Dependency Injection para FastAPI
# ============================================================================


def get_retrieval_service(
    settings: Settings = Depends(get_settings_dependency),
) -> RetrievalService:
    """
    Dependency injection de ``RetrievalService`` para los controladores FastAPI.

    Inicializa ``RetieVectorStore`` (Singleton) con la configuración del entorno
    y lo inyecta en ``RetrievalService``. FastAPI llama esta función
    automáticamente al resolver ``Depends(get_retrieval_service)``.

    Args:
        settings: Configuración de la aplicación (inyectada por FastAPI).

    Returns:
        RetrievalService: Instancia del servicio lista para usar.

    Raises:
        RuntimeError: Si no se puede conectar a ChromaDB.

    Uso en un controlador:
        ```python
        from services import get_retrieval_service, RetrievalService
        from fastapi import Depends

        @router.post("/analyze")
        async def analyze(
            request: AnalysisRequest,
            retrieval: RetrievalService = Depends(get_retrieval_service),
        ):
            fragments = retrieval.find_relevant_fragments(
                query_text=request.description,
                top_k=3,
            )
        ```
    """
    vector_store = RetieVectorStore.get_instance(
        api_key=settings.openai_api_key,
        mode=settings.chroma_mode,
        persist_dir=settings.chroma_persist_dir,
        chroma_host=settings.chroma_host,
        chroma_port=settings.chroma_port,
        collection_name=settings.chroma_collection_name,
        embedding_model=settings.openai_embedding_model,
    )
    return RetrievalService(vector_store=vector_store)
