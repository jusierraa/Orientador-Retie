"""
============================================================================
ORIENTADOR RETIE - Almacén Vectorial ChromaDB
============================================================================
Descripción: Módulo de infraestructura RAG que encapsula ChromaDB como base
             de datos vectorial y OpenAI como motor de embeddings.

             Responsabilidades (SRP):
               - Inicializar y gestionar el cliente ChromaDB (Singleton).
               - Vectorizar fragmentos del RETIE con text-embedding-3-small.
               - Indexar documentos y ejecutar búsquedas semánticas.

Autor: Database Engineering Team
Fecha: Abril 2026

Patrones aplicados:
  - Singleton  : Un único cliente ChromaDB por proceso (evita conexiones
                 redundantes y garantiza consistencia transaccional).
  - Adapter    : OpenAIEmbeddingAdapter desacopla la API de OpenAI del
                 resto del módulo; cambiar el proveedor solo requiere
                 reimplementar esta clase.
  - Factory    : _build_chroma_client() abstrae la creación según el modo
                 de despliegue (local vs Docker/HTTP).

Modos de operación:
  - "local": chromadb.PersistentClient → datos en disco (desarrollo)
  - "http" : chromadb.HttpClient       → servicio Docker (producción)

Dependencias:
  - chromadb==0.4.22
  - openai==1.12.0
============================================================================
"""

import logging
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_core.documents import Document
from openai import OpenAI, RateLimitError, APIError

logger = logging.getLogger(__name__)


# ============================================================================
# Constantes del módulo
# ============================================================================

# Máx. documentos por lote al llamar la API de embeddings.
# OpenAI admite hasta 2048, pero 100 es un tamaño seguro y predecible.
EMBEDDING_BATCH_SIZE: int = 100

# Reintentos ante RateLimitError de OpenAI (con backoff exponencial)
MAX_RETRIES: int = 3
RETRY_BASE_DELAY: float = 2.0  # segundos

# Nombre de la colección en ChromaDB
COLLECTION_NAME: str = "retie_normativa"


# ============================================================================
# Adapter: OpenAI Embeddings
# ============================================================================


class OpenAIEmbeddingAdapter:
    """
    Adapter sobre la API de OpenAI Embeddings.

    Encapsula `text-embedding-3-small` (1536 dimensiones) y expone una
    interfaz limpia independiente del SDK de OpenAI, facilitando el cambio
    futuro a otro proveedor (p.ej. Cohere, HuggingFace) sin modificar
    `RetieVectorStore`.

    Attributes:
        model (str): Modelo de embeddings usado.
        dimensions (int): Dimensiones del vector de salida.
    """

    def __init__(self, api_key: str, model: str = "text-embedding-3-small") -> None:
        """
        Args:
            api_key: API Key de OpenAI (nunca hardcodear, pasar desde config).
            model:   Modelo de embeddings. Default: text-embedding-3-small.
        """
        self._client = OpenAI(api_key=api_key)
        self.model = model
        self.dimensions = 1536  # Dimensiones por defecto de text-embedding-3-small
        logger.debug(f"OpenAIEmbeddingAdapter inicializado | modelo={self.model}")

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Genera embeddings para una lista de textos (modo indexación).

        Procesa en lotes de EMBEDDING_BATCH_SIZE para respetar los límites
        de la API de OpenAI y aplica backoff exponencial ante RateLimitError.

        Args:
            texts: Lista de fragmentos de texto a vectorizar.

        Returns:
            List[List[float]]: Lista de vectores de embeddings (1536 dims c/u).

        Raises:
            ValueError: Si la lista de textos está vacía.
            RuntimeError: Si la API de OpenAI falla tras todos los reintentos.
        """
        if not texts:
            raise ValueError("La lista de textos para embedding no puede estar vacía.")

        all_embeddings: List[List[float]] = []
        total_batches = (len(texts) + EMBEDDING_BATCH_SIZE - 1) // EMBEDDING_BATCH_SIZE

        for batch_num, start in enumerate(range(0, len(texts), EMBEDDING_BATCH_SIZE), 1):
            batch = texts[start : start + EMBEDDING_BATCH_SIZE]
            logger.info(
                f"Generando embeddings: lote {batch_num}/{total_batches} ({len(batch)} textos)"
            )
            batch_embeddings = self._embed_with_retry(batch)
            all_embeddings.extend(batch_embeddings)

        logger.info(
            f"Embeddings generados: {len(all_embeddings)} vectores x {self.dimensions} dims"
        )
        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """
        Genera el embedding de una consulta de búsqueda (modo retrieval).

        Args:
            text: Texto de la consulta del usuario.

        Returns:
            List[float]: Vector de embedding de 1536 dimensiones.
        """
        if not text or not text.strip():
            raise ValueError("El texto de consulta no puede estar vacío.")

        result = self._embed_with_retry([text.strip()])
        return result[0]

    def _embed_with_retry(self, texts: List[str]) -> List[List[float]]:
        """
        Llama a la API de embeddings con reintentos y backoff exponencial.

        Args:
            texts: Lote de textos a vectorizar.

        Returns:
            List[List[float]]: Vectores de embeddings.

        Raises:
            RuntimeError: Si se agotan los reintentos.
        """
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self._client.embeddings.create(
                    model=self.model,
                    input=texts,
                    encoding_format="float",
                )
                # La API devuelve los embeddings en el mismo orden que la entrada
                return [item.embedding for item in response.data]

            except RateLimitError as e:
                delay = RETRY_BASE_DELAY**attempt
                logger.warning(
                    f"RateLimitError de OpenAI (intento {attempt}/{MAX_RETRIES}). "
                    f"Reintentando en {delay:.1f}s... | {e}"
                )
                if attempt == MAX_RETRIES:
                    raise RuntimeError(
                        f"Se agotaron {MAX_RETRIES} reintentos ante RateLimitError de OpenAI."
                    ) from e
                time.sleep(delay)

            except APIError as e:
                raise RuntimeError(f"Error de la API de OpenAI al generar embeddings: {e}") from e

        # MyPy requiere un return explícito aunque sea unreachable
        raise RuntimeError("Código inalcanzable: _embed_with_retry no retornó.")


# ============================================================================
# Singleton Factory: ChromaDB Client
# ============================================================================


def _build_chroma_client(
    mode: str,
    persist_dir: str,
    host: str,
    port: int,
) -> chromadb.ClientAPI:
    """
    Factory que construye el cliente ChromaDB según el modo de despliegue.

    Args:
        mode:        "local" → PersistentClient | "http" → HttpClient
        persist_dir: Directorio de datos (solo para mode="local").
        host:        Host del servicio ChromaDB (solo para mode="http").
        port:        Puerto del servicio ChromaDB (solo para mode="http").

    Returns:
        chromadb.ClientAPI: Cliente ChromaDB listo para usar.

    Raises:
        ValueError: Si el modo no es "local" ni "http".
        RuntimeError: Si no se puede conectar al servidor ChromaDB en modo http.
    """
    mode = mode.strip().lower()

    if mode == "local":
        persist_path = Path(persist_dir)
        persist_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"ChromaDB PersistentClient → {persist_path}")
        return chromadb.PersistentClient(
            path=str(persist_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    elif mode == "http":
        logger.info(f"ChromaDB HttpClient → http://{host}:{port}")
        return chromadb.HttpClient(
            host=host,
            port=port,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    else:
        raise ValueError(
            f"Modo ChromaDB desconocido: '{mode}'. "
            "Valores válidos: 'local' (desarrollo) o 'http' (Docker)."
        )


# ============================================================================
# Clase principal: RetieVectorStore (Singleton)
# ============================================================================


class RetieVectorStore:
    """
    Almacén vectorial Singleton para el reglamento RETIE.

    Combina ChromaDB (almacenamiento y búsqueda vectorial) con
    OpenAIEmbeddingAdapter (generación de vectores) en una interfaz
    unificada para el pipeline RAG del Orientador RETIE.

    La colección ``retie_normativa`` se crea automáticamente si no existe;
    si ya existe, se reutiliza sin errores (idempotencia garantizada).

    Thread-Safety: El Singleton está protegido por un Lock para entornos
    con concurrencia (múltiples workers de uvicorn).

    Example:
        >>> store = RetieVectorStore.get_instance(
        ...     api_key="sk-...",
        ...     mode="local",
        ...     persist_dir="data/vector_db",
        ... )
        >>> chunks = processor.load_and_split("data/raw/RETIE.pdf")
        >>> indexed = store.add_documents(chunks)
        >>> print(f"Indexados: {indexed} fragmentos")
        >>>
        >>> results = store.similarity_search("resistencia de puesta a tierra", k=5)
        >>> for doc in results:
        ...     print(doc.page_content[:200])
    """

    _instance: Optional["RetieVectorStore"] = None
    _lock: threading.Lock = threading.Lock()

    def __init__(
        self,
        api_key: str,
        mode: str = "http",
        persist_dir: str = "/app/data/vector_db",
        chroma_host: str = "chromadb",
        chroma_port: int = 8000,
        collection_name: str = COLLECTION_NAME,
        embedding_model: str = "text-embedding-3-small",
    ) -> None:
        """
        Inicializa el almacén vectorial.

        No llamar directamente; usar ``get_instance()`` para respetar el Singleton.

        Args:
            api_key:         API Key de OpenAI.
            mode:            Modo ChromaDB: "local" o "http".
            persist_dir:     Directorio local para PersistentClient.
            chroma_host:     Host del servicio ChromaDB (modo http).
            chroma_port:     Puerto del servicio ChromaDB (modo http).
            collection_name: Nombre de la colección en ChromaDB.
            embedding_model: Modelo de OpenAI para embeddings.
        """
        self._embedding_adapter = OpenAIEmbeddingAdapter(
            api_key=api_key,
            model=embedding_model,
        )
        self._chroma_client = _build_chroma_client(
            mode=mode,
            persist_dir=persist_dir,
            host=chroma_host,
            port=chroma_port,
        )
        self._collection = self._get_or_create_collection(collection_name)

    # -------------------------------------------------------------------------
    # Singleton Factory
    # -------------------------------------------------------------------------

    @classmethod
    def get_instance(
        cls,
        api_key: str,
        mode: str = "http",
        persist_dir: str = "/app/data/vector_db",
        chroma_host: str = "chromadb",
        chroma_port: int = 8000,
        collection_name: str = COLLECTION_NAME,
        embedding_model: str = "text-embedding-3-small",
    ) -> "RetieVectorStore":
        """
        Retorna la instancia única del almacén vectorial (Singleton).

        La primera llamada crea la instancia; las llamadas subsecuentes
        devuelven la misma instancia sin recrear conexiones.

        Args:
            Idénticos a ``__init__``. Solo se usan en la primera llamada.

        Returns:
            RetieVectorStore: Instancia única del almacén.
        """
        if cls._instance is None:
            with cls._lock:
                # Double-checked locking para thread-safety
                if cls._instance is None:
                    logger.info("Creando instancia RetieVectorStore (Singleton)...")
                    cls._instance = cls(
                        api_key=api_key,
                        mode=mode,
                        persist_dir=persist_dir,
                        chroma_host=chroma_host,
                        chroma_port=chroma_port,
                        collection_name=collection_name,
                        embedding_model=embedding_model,
                    )
                    logger.info("RetieVectorStore inicializado correctamente.")
        return cls._instance

    # -------------------------------------------------------------------------
    # API Pública
    # -------------------------------------------------------------------------

    def add_documents(self, chunks: List[Document]) -> int:
        """
        Vectoriza e indexa una lista de fragmentos del RETIE en ChromaDB.

        Flujo:
          1. Extraer textos y metadata de cada Document.
          2. Generar embeddings en lotes (OpenAI text-embedding-3-small).
          3. Construir IDs únicos y limpiar metadata (tipos compatibles con ChromaDB).
          4. Insertar en ChromaDB con ``upsert`` (idempotente: re-indexar no duplica).

        Args:
            chunks: Lista de ``langchain.schema.Document`` del procesador RETIE.

        Returns:
            int: Número de fragmentos indexados correctamente.

        Raises:
            ValueError: Si la lista de chunks está vacía.
            RuntimeError: Si falla la generación de embeddings o la inserción.
        """
        if not chunks:
            raise ValueError("La lista de chunks no puede estar vacía.")

        logger.info(f"Iniciando indexación de {len(chunks)} fragmentos en ChromaDB...")

        texts, ids, metadatas = self._prepare_documents(chunks)

        # Generar embeddings para todos los textos
        try:
            embeddings = self._embedding_adapter.embed_documents(texts)
        except RuntimeError as e:
            raise RuntimeError(f"Error al generar embeddings: {e}") from e

        # Insertar en ChromaDB (upsert = crear o actualizar si el ID ya existe)
        try:
            self._collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas,
            )
        except Exception as e:
            raise RuntimeError(f"Error al insertar documentos en ChromaDB: {e}") from e

        count = self._collection.count()
        logger.info(
            f"Indexación completada. Fragmentos insertados: {len(chunks)} | "
            f"Total en colección '{self._collection.name}': {count}"
        )
        return len(chunks)

    def similarity_search(
        self,
        query: str,
        k: int = 5,
        filter_metadata: Optional[Dict] = None,
    ) -> List[Document]:
        """
        Realiza búsqueda semántica en el reglamento RETIE.

        Convierte la consulta en un embedding y busca los ``k`` fragmentos
        más similares usando distancia coseno en ChromaDB.

        Args:
            query:           Pregunta o descripción del usuario.
            k:               Número de fragmentos a recuperar (default: 5).
            filter_metadata: Filtros opcionales sobre metadata (p.ej. {"page": 42}).

        Returns:
            List[Document]: Los ``k`` fragmentos más relevantes del RETIE,
            ordenados por relevancia descendente.

        Raises:
            ValueError: Si la consulta está vacía o la colección está vacía.
        """
        if not query or not query.strip():
            raise ValueError("La consulta no puede estar vacía.")

        total = self._collection.count()
        if total == 0:
            raise ValueError(
                "La colección ChromaDB está vacía. " "Ejecuta el script de ingestión primero."
            )

        query_embedding = self._embedding_adapter.embed_query(query)

        query_kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": min(k, total),
            "include": ["documents", "metadatas", "distances"],
        }
        if filter_metadata:
            query_kwargs["where"] = filter_metadata

        results = self._collection.query(**query_kwargs)

        documents = self._parse_query_results(results)
        logger.info(
            f"Búsqueda semántica completada | query='{query[:60]}...' | "
            f"resultados={len(documents)}"
        )
        return documents

    def collection_info(self) -> Dict:
        """
        Retorna información de estado de la colección ChromaDB.

        Returns:
            Dict con: nombre, total de documentos, y estado de disponibilidad.
        """
        try:
            count = self._collection.count()
            return {
                "collection_name": self._collection.name,
                "total_documents": count,
                "status": "available",
                "embedding_model": self._embedding_adapter.model,
            }
        except Exception as e:
            return {
                "collection_name": COLLECTION_NAME,
                "total_documents": 0,
                "status": f"error: {e}",
                "embedding_model": self._embedding_adapter.model,
            }

    def is_populated(self) -> bool:
        """
        Verifica si la colección tiene datos indexados.

        Returns:
            bool: True si hay al menos un documento en la colección.
        """
        return self._collection.count() > 0

    # -------------------------------------------------------------------------
    # Métodos privados
    # -------------------------------------------------------------------------

    def _get_or_create_collection(self, collection_name: str) -> chromadb.Collection:
        """
        Obtiene la colección si existe o la crea si no existe.

        ChromaDB's ``get_or_create_collection`` es idempotente: no lanza
        excepción si la colección ya existe, simplemente la retorna.
        La distancia coseno es la métrica óptima para embeddings de texto.

        Args:
            collection_name: Nombre de la colección.

        Returns:
            chromadb.Collection: Colección lista para usar.
        """
        existing = [c.name for c in self._chroma_client.list_collections()]

        if collection_name in existing:
            logger.info(
                f"Colección '{collection_name}' encontrada en ChromaDB "
                f"(reutilizando, no se pierden datos)."
            )
        else:
            logger.info(f"Colección '{collection_name}' no existe. Creando nueva...")

        collection = self._chroma_client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},  # Métrica coseno para texto
        )

        logger.info(
            f"Colección '{collection_name}' lista | " f"documentos actuales: {collection.count()}"
        )
        return collection

    @staticmethod
    def _prepare_documents(
        chunks: List[Document],
    ) -> Tuple[List[str], List[str], List[Dict]]:
        """
        Extrae y limpia textos, IDs y metadata de los Documents de LangChain.

        ChromaDB exige que los valores de metadata sean únicamente:
        str, int, float o bool. Se eliminan None y listas/dicts anidados.

        Args:
            chunks: Lista de Document de LangChain.

        Returns:
            Tuple[texts, ids, metadatas]: Listas paralelas listas para ChromaDB.
        """
        texts: List[str] = []
        ids: List[str] = []
        metadatas: List[Dict] = []

        for chunk in chunks:
            text = chunk.page_content.strip()
            if not text:
                continue  # Saltar chunks vacíos

            texts.append(text)

            # ID determinístico: permite re-indexar sin crear duplicados
            chunk_idx = chunk.metadata.get("chunk_index", len(texts) - 1)
            ids.append(f"retie_chunk_{chunk_idx:05d}")

            # Limpiar metadata: ChromaDB solo acepta tipos primitivos
            clean_meta: Dict = {}
            for key, value in chunk.metadata.items():
                if isinstance(value, (str, int, float, bool)):
                    clean_meta[key] = value
                elif value is None:
                    clean_meta[key] = ""  # Normalizar None a string vacío
                else:
                    clean_meta[key] = str(value)  # Convertir tipos complejos
            metadatas.append(clean_meta)

        return texts, ids, metadatas

    @staticmethod
    def _parse_query_results(results: Dict) -> List[Document]:
        """
        Convierte la respuesta de ChromaDB a una lista de Document de LangChain.

        Args:
            results: Dict crudo retornado por ``collection.query()``.

        Returns:
            List[Document]: Documentos con texto, metadata y distancia coseno.
        """
        documents: List[Document] = []

        raw_docs = results.get("documents", [[]])[0]
        raw_metas = results.get("metadatas", [[]])[0]
        raw_distances = results.get("distances", [[]])[0]

        for text, meta, distance in zip(raw_docs, raw_metas, raw_distances):
            meta["similarity_score"] = round(1 - distance, 4)  # Coseno → similitud
            documents.append(Document(page_content=text, metadata=meta))

        return documents
